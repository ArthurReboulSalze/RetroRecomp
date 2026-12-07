"""Rounded shapes for the converter's windows (the Multiplayer window first, Arthur's proposal A of 19 Nov 2026).

Tk has no rounded corners. Here they are pictures drawn with Pillow at four times the size and reduced, so edges are smooth:
- `Look` makes rounded ttk styles (a card, a segmented toggle) as 9-slice `image` elements, and gives the global skin
  (rounded_skin.py, the one mechanism for buttons) the explicit colours of a pill button. The widgets stay ttk
  widgets: focus, Tab and the gamepad's focus moves, any text length and every interface language work as for any button.
- `RoundButton` is the room's big round button, in pixel art since Arthur's pick of 7 Dec 2026 (design A: an arcade
  push-button): a Canvas with a face drawn on a pixel grid in the theme's colours, its word and caption in Tk text. It takes
  the focus; Return, space and a click press it; a 1-pixel ring in the theme's text colour shows the focus.
- small pictures: a status dot, an avatar disc, signal bars, a few line icons.
ttk element names are global to the Tk interpreter, so each `Look` tags its elements; style names stay readable."""
from __future__ import annotations

import functools
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from . import tk_later
from .rounded_skin import CENTER, install

S = 4                    # supersampling
CARD_CENTER = 64         # a card's 9-slice middle: ttk TILES it over the card, so a 2 px one meant ~100,000 draws per repaint of an
                         # 800 x 500 card (seconds per redraw of the Multiplayer window, Arthur 19 Nov 2026); 64 px: about a hundred


def rgb(colour):
    colour = colour.lstrip('#')
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def rounded_box(w, h, r, fill, bg, outline=None, width=1):
    """A new picture each time, copied from one drawn once for the same values (as rounded_skin.box_image: every window
    draws the same boxes again)."""
    return _rounded_box(w, h, r, fill, bg, outline, width).copy()


@functools.lru_cache(maxsize=128)
def _rounded_box(w, h, r, fill, bg, outline, width):
    image = Image.new('RGB', (w * S, h * S), rgb(bg))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=r * S, fill=rgb(fill),
                                            outline=rgb(outline) if outline else None, width=width * S if outline else 0)
    return image.resize((w, h), Image.LANCZOS)


class Look:
    """The rounded ttk styles of one window; keeps its pictures alive as long as the window."""
    count = 0

    def __init__(self, master, colours, font):
        self.master, self.c, self.font = master, colours, font
        self.images = []
        self.style = ttk.Style(master)
        Look.count += 1
        self.tag = f'rr{Look.count}'
        self.made = set()
        self.recipes = {}                # name -> (method, args, kwargs): what refresh() makes again when the shape changes

    def photo(self, image):
        picture = ImageTk.PhotoImage(image, master=self.master)
        self.images.append(picture)
        return picture

    def _element(self, name, *specs, border, padding=None):
        element = f'{name}.{self.tag}.bg'
        # An image element asks for its picture's size unless told otherwise, and the pictures are wide (a 9-slice middle of CENTER or
        # CARD_CENTER px, ttk tiles it): without these two options a segmented control's half asked for a 268 x 268 square and a card for
        # at least 90 x 90. The minimum is the two corners, as in rounded_skin.Skin.element.
        options = {'border': border, 'sticky': 'nsew', 'width': 2 * border, 'height': 2 * border}
        if padding is not None:
            options['padding'] = padding
        self.style.element_create(element, 'image', *specs, **options)
        self.made.add(name)
        return element

    def card(self, name, fill, bg, radius=14, outline=None):
        """A rounded frame style 'name.TFrame' (9-slice: any size); with rounded corners off, a flat fill."""
        self.remember('card', name, fill, bg, radius, outline=outline)
        if self.skin.plain:
            self.style.layout(f'{name}.TFrame', self.style.layout('TFrame'))
            self.style.configure(f'{name}.TFrame', background=fill)
            self.skin.styled_surfaces[f'{name}.TFrame'] = fill
            self.made.add(name)
            return f'{name}.TFrame'
        size = radius * 2 + 2 + CARD_CENTER
        element = self._element(name, self.photo(rounded_box(size, size, radius, fill, bg, outline)), border=radius + 1)
        self.style.layout(f'{name}.TFrame', [(element, {'sticky': 'nsew'})])
        self.skin.styled_surfaces[f'{name}.TFrame'] = fill      # what stands on the card paints its corners with the card's colour
        return f'{name}.TFrame'

    def remember(self, method, name, *args, **kwargs):
        self.recipes[name] = (method, (name,) + args, kwargs)
        self.skin.watchers.add(self)

    def refresh(self):
        """The skin changed shape (Options, Rounded corners): make the cards and toggles again, with new element names (ttk cannot
        redefine one) and new pictures; the old pictures are released once no style points at them."""
        Look.count += 1
        self.tag = f'rr{Look.count}'
        old, self.images = self.images, []
        for method, args, kwargs in list(self.recipes.values()):
            getattr(self, method)(*args, **kwargs)
        del old[:]

    @property
    def skin(self):
        """The window's rounded skin (retrorecomp/rounded_skin.py): the one mechanism that draws every rounded button."""
        root = self.master._root()
        return getattr(root, '_rounded_skin', None) or install(root)

    def pill_button(self, name, fill, hover, text, bg, radius=12, *, disabled=None, outline=None, size=10, bold=False,
                    padding=(12, 5), ring=None):
        """A rounded button style 'name.TButton' with explicit colours: it only configures the ttk style (fill, hover, outline,
        greyed look, label) and asks the global skin to round it, with `bg` as the colour of its corners and `radius` as its own
        radius. With `ring` (a colour) the keyboard's and the gamepad's focus is a 2 px ring of that colour in the button's own
        edge; without it the skin's (gold, or light on a gold button)."""
        style_name = f'{name}.TButton'
        grey = disabled or self.c['panel']
        edge = outline or hover
        self.style.configure(style_name, background=fill, bordercolor=outline or fill, foreground=text, padding=padding,
                             anchor='center', font=(self.font, size, 'bold' if bold else 'normal'), focuscolor=self.c['gold'])
        self.style.map(style_name, background=[('disabled', grey), ('pressed', hover), ('active', hover)],
                       foreground=[('disabled', self.c['disabled'])],
                       bordercolor=[('disabled', grey), ('pressed', edge), ('active', edge)])
        self.skin.skin(style_name, 'button', surface=bg, radius=radius, ring=ring)
        self.made.add(name)
        return style_name

    def segment(self, name, track, chosen, hover, radius=13, size=10):
        """A segmented toggle: Radiobuttons whose chosen one is a gold pill on a dark track (put them in a `track` card); with
        rounded corners off, a gold rectangle (the label's own background, no picture)."""
        self.remember('segment', name, track, chosen, hover, radius=radius, size=size)
        inner = [('Radiobutton.padding', {'sticky': 'nsew', 'children': [('Radiobutton.focus', {'sticky': 'nsew', 'children': [
            ('Radiobutton.label', {'sticky': 'nsew'})]})]})]
        if self.skin.plain:
            # a border element fills the label's rectangle with the style's background (a bare label paints nothing behind it)
            self.style.layout(f'{name}.TRadiobutton', [('Button.border', {'sticky': 'nsew', 'border': '1', 'children': inner})])
            self.style.configure(f'{name}.TRadiobutton', relief='flat', borderwidth=0, bordercolor=track, lightcolor=track,
                                 darkcolor=track)
            self.style.map(f'{name}.TRadiobutton', background=[('selected', chosen), ('active', hover), ('!selected', track)])
        else:
            edge = radius * 2 + 2 + CENTER          # the middle is tiled: wide, so few draws (see CARD_CENTER)
            off = self.photo(rounded_box(edge, edge, radius, track, track))
            on = self.photo(rounded_box(edge, edge, radius, chosen, track))
            over = self.photo(rounded_box(edge, edge, radius, hover, track))
            element = self._element(name, off, ('selected', on), ('active', over), border=radius + 1, padding=2)
            self.style.layout(f'{name}.TRadiobutton', [(element, {'sticky': 'nsew', 'children': inner})])
        self.style.configure(f'{name}.TRadiobutton', foreground=self.c['muted'], padding=(16, 5), anchor='center',
                             font=(self.font, size, 'bold'), focuscolor=self.c['gold'])
        self.style.map(f'{name}.TRadiobutton', foreground=[('disabled', self.c['disabled']),
                                                          ('selected', self.c['gold_text']), ('active', self.c['text'])])
        return f'{name}.TRadiobutton'

    # ---- small pictures ----

    def dot(self, colour, bg, size=12):
        image = Image.new('RGB', (size * S, size * S), rgb(bg))
        ImageDraw.Draw(image).ellipse((S, S, size * S - S, size * S - S), fill=rgb(colour))
        return self.photo(image.resize((size, size), Image.LANCZOS))

    def avatar(self, colour, bg, size=30):
        image = Image.new('RGB', (size * S, size * S), rgb(bg))
        ImageDraw.Draw(image).ellipse((0, 0, size * S - 1, size * S - 1), fill=rgb(colour))
        return self.photo(image.resize((size, size), Image.LANCZOS))

    def bars(self, level, on, off, bg, size=14):
        image = Image.new('RGB', (size * S, size * S), rgb(bg))
        draw = ImageDraw.Draw(image)
        for i in range(4):
            h, x = (i + 1) * size * S // 4, i * size * S // 4
            draw.rounded_rectangle((x + S, size * S - h, x + size * S // 4 - S, size * S - 1), radius=S,
                                   fill=rgb(on if i < level else off))
        return self.photo(image.resize((size, size), Image.LANCZOS))

    def icon(self, kind, colour, bg, size=16):
        image = Image.new('RGB', (size * S, size * S), rgb(bg))
        draw_icon(ImageDraw.Draw(image), kind, size * S / 2, size * S / 2, size * S * 0.42, rgb(colour), S * 1.6)
        return self.photo(image.resize((size, size), Image.LANCZOS))


def draw_icon(draw, kind, cx, cy, r, colour, width):
    w = max(1, round(width))
    thin = max(1, w // 2)
    if kind == 'tick':
        draw.line([(cx - r * 0.75, cy + r * 0.02), (cx - r * 0.2, cy + r * 0.55), (cx + r * 0.8, cy - r * 0.55)], fill=colour,
                  width=w, joint='curve')
    elif kind == 'play':
        draw.polygon([(cx - r * 0.5, cy - r * 0.75), (cx + r * 0.8, cy), (cx - r * 0.5, cy + r * 0.75)], fill=colour)
    elif kind == 'wait':           # an hourglass
        draw.line([(cx - r * 0.55, cy - r * 0.8), (cx + r * 0.55, cy - r * 0.8)], fill=colour, width=w)
        draw.line([(cx - r * 0.55, cy + r * 0.8), (cx + r * 0.55, cy + r * 0.8)], fill=colour, width=w)
        draw.polygon([(cx - r * 0.45, cy - r * 0.7), (cx + r * 0.45, cy - r * 0.7), (cx, cy)], outline=colour, width=thin)
        draw.polygon([(cx - r * 0.45, cy + r * 0.7), (cx + r * 0.45, cy + r * 0.7), (cx, cy)], fill=colour)
    elif kind == 'stop':           # refused: an exclamation mark
        draw.line([(cx, cy - r * 0.8), (cx, cy + r * 0.25)], fill=colour, width=round(w * 1.2))
        d = w * 0.8
        draw.ellipse((cx - d, cy + r * 0.6 - d, cx + d, cy + r * 0.6 + d), fill=colour)
    elif kind == 'copy':
        draw.rounded_rectangle((cx - r * 0.4, cy - r * 0.7, cx + r * 0.75, cy + r * 0.45), radius=r * 0.15, outline=colour,
                               width=thin)
        draw.rounded_rectangle((cx - r * 0.75, cy - r * 0.35, cx + r * 0.4, cy + r * 0.8), radius=r * 0.15, outline=colour,
                               width=thin)
    elif kind == 'globe':
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=colour, width=thin)
        draw.ellipse((cx - r * 0.45, cy - r, cx + r * 0.45, cy + r), outline=colour, width=thin)
        draw.line([(cx - r, cy), (cx + r, cy)], fill=colour, width=thin)
    elif kind == 'nearby':         # the PCs nearby: a dot and two waves either side (the « Visible » switch's sign)
        dot = r * 0.18
        draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=colour)
        for scale in (0.5, 0.9):
            box = (cx - r * scale, cy - r * scale, cx + r * scale, cy + r * scale)
            draw.arc(box, 140, 220, fill=colour, width=thin)
            draw.arc(box, -40, 40, fill=colour, width=thin)
    elif kind == 'home':
        draw.polygon([(cx - r * 0.9, cy - r * 0.05), (cx, cy - r * 0.85), (cx + r * 0.9, cy - r * 0.05)], outline=colour,
                     width=thin)
        draw.rectangle((cx - r * 0.6, cy - r * 0.05, cx + r * 0.6, cy + r * 0.8), outline=colour, width=thin)
    elif kind == 'shield':
        draw.polygon([(cx, cy - r), (cx + r * 0.8, cy - r * 0.6), (cx + r * 0.65, cy + r * 0.3), (cx, cy + r),
                      (cx - r * 0.65, cy + r * 0.3), (cx - r * 0.8, cy - r * 0.6)], outline=colour, width=thin)
    elif kind == 'fold_closed':
        draw.polygon([(cx - r * 0.35, cy - r * 0.6), (cx + r * 0.45, cy), (cx - r * 0.35, cy + r * 0.6)], fill=colour)
    elif kind == 'fold_open':
        draw.polygon([(cx - r * 0.6, cy - r * 0.35), (cx + r * 0.6, cy - r * 0.35), (cx, cy + r * 0.45)], fill=colour)
    elif kind == 'up':
        draw.polygon([(cx - r * 0.6, cy + r * 0.3), (cx + r * 0.6, cy + r * 0.3), (cx, cy - r * 0.45)], fill=colour)
    elif kind == 'down':
        draw.polygon([(cx - r * 0.6, cy - r * 0.3), (cx + r * 0.6, cy - r * 0.3), (cx, cy + r * 0.45)], fill=colour)


# The round button's looks: face light, face dark, rim, label colour, icon colour.
# The big button's states, as the room says them (look, icon), drawn in the theme's own colours (themes.PALETTE, read at each
# draw: the skin can change while the window is open): the accent to launch, green when ready, disabled while waiting, error
# when blocked. Only the first two can be pressed.
LOOK_COLOURS = {'gold': 'gold', 'green': 'green', 'grey': 'disabled', 'refused': 'error'}
PRESSABLE = ('gold', 'green')
PIXEL_GRID = 44          # the face's pixel grid: a 40-pixel round button and room for the 1-pixel focus ring
PIXEL_ICONS = {          # 9 x 9, one per state: each reads without colour (play, tick, hourglass, stop)
    'play': ('110000000', '111100000', '111111000', '111111110', '111111111', '111111110', '111111000', '111100000', '110000000'),
    'tick': ('000000000', '000000011', '000000111', '000001110', '110011100', '111111000', '011110000', '001100000', '000000000'),
    'wait': ('111111111', '010000010', '001000100', '000101000', '000010000', '000101000', '001010100', '010101010', '111111111'),
    'stop': ('000000000', '011111110', '011111110', '011111110', '011111110', '011111110', '011111110', '011111110', '000000000'),
}


def _shade(colour, factor):
    if factor >= 1:
        return tuple(min(255, int(v + (255 - v) * (factor - 1))) for v in colour)
    return tuple(int(v * factor) for v in colour)


def state_colours(look):
    """(face, ink, word) of a state in the current theme: the face in its theme colour; the ink on it gold_text on the accent,
    else black or white, whichever reads better; the word under the button in the face's colour, the theme's muted while
    waiting (information, never a greyed control: the interface specialist, 7 Dec 2026)."""
    from . import themes
    palette = themes.PALETTE
    key = LOOK_COLOURS.get(look, 'disabled')
    face = palette[key]
    if key == 'gold':
        ink = palette['gold_text']
    else:
        ink = '#141414' if themes.contrast_ratio(face, '#141414') >= themes.contrast_ratio(face, '#ffffff') else '#ffffff'
    word = palette['muted'] if key == 'disabled' else face
    # the word is text: 4.5:1 on the card at least; a light theme's accent or green is pulled toward its text colour until then
    step = 0
    while themes.contrast_ratio(word, palette['card']) < 4.5 and step < 10:
        step += 1
        word = themes.mix(face, palette['text'], step / 10)
    return face, ink, word


def pixel_face(unit, look, icon, bg, focus):
    """The round button in pixel art (Arthur's pick A, 7 Dec 2026): a dark bezel, the face in the state's colour with a light
    crescent, its pictogram in the middle, drawn on PIXEL_GRID and enlarged `unit` times without smoothing (a whole factor
    only, never a fraction, so every pixel stays square at any scale). The focus is a 1-pixel ring in the theme's text colour."""
    return _pixel_face(unit, look, icon, bg, bool(focus), state_colours(look)[:2], _text_colour()).copy()


def _text_colour():
    from . import themes
    return themes.PALETTE['text']


@functools.lru_cache(maxsize=64)
def _pixel_face(unit, look, icon, bg, focus, colours, text):
    face, ink = (rgb(colour) for colour in colours)
    grid = Image.new('RGB', (PIXEL_GRID, PIXEL_GRID), rgb(bg))
    draw = ImageDraw.Draw(grid)
    c = PIXEL_GRID // 2
    if focus:
        draw.ellipse((c - 22, c - 22, c + 21, c + 21), outline=rgb(text))
    draw.ellipse((c - 20, c - 20, c + 20, c + 20), fill=_shade(face, 0.3))            # the bezel
    draw.ellipse((c - 17, c - 15, c + 17, c + 19), fill=_shade(face, 0.55))           # the face's side
    draw.ellipse((c - 17, c - 17, c + 17, c + 16), fill=face)                         # the face
    draw.arc((c - 14, c - 14, c + 13, c + 13), 190, 260, fill=_shade(face, 1.45), width=2)   # its light crescent
    pixels = grid.load()
    for row, line in enumerate(PIXEL_ICONS.get(icon, PIXEL_ICONS['wait'])):
        for column, bit in enumerate(line):
            if bit == '1':
                pixels[c - 4 + column, c - 5 + row] = ink
    return grid.resize((PIXEL_GRID * unit, PIXEL_GRID * unit), Image.NEAREST)


def latin(text):
    """Whether `text` is in a Latin script: the pixel word font (ui_fonts.MONO_FAMILY) holds Latin only."""
    return all(ord(character) < 0x250 for character in text)


def shown_word(text):
    """The word under the button: in capitals in a Latin script (the pixel font); as the catalogue writes it otherwise (the
    shipped font subsets hold the catalogue's characters: an upper-cased Cyrillic word would lose letters)."""
    if not latin(text):
        return text
    # the fixed-width pixel font makes the French space before ! and ? a hole: the word keeps the mark, not the space
    return text.upper().replace(' !', '!').replace(' ?', '?')


class RoundButton(tk.Canvas):
    """The room's big round button, in pixel art (Arthur's pick A, 7 Dec 2026). `set(look, icon, text, caption)` changes its
    state; only the gold and green looks can be pressed (grey: waiting, refused: blocked). Its word is drawn under it in the
    pixel font (Latin) or the window's font (other scripts), the caption under the word, wrapped to `caption_width`.
    `diameter`: the room it has; the face is the largest whole multiple of PIXEL_GRID that fits."""

    def __init__(self, parent, *, diameter, bg, font, command=None, caption_width=None, caption_colour=None):
        self.unit = max(2, diameter // PIXEL_GRID)
        self.d = PIXEL_GRID * self.unit
        self.bg, self.font, self.command = bg, font, command
        self.margin = 4
        self.caption_width = caption_width or self.d + 80
        self.caption_colour = caption_colour
        width = max(self.d + self.margin * 2, self.caption_width)
        super().__init__(parent, width=width, height=self.d + self.margin, bg=bg, highlightthickness=0, takefocus=1)
        self.fonts = {}                  # Tk fonts by (family, pixels), measured, made once
        # The room never jumps between states: room for two lines of the word and three of the caption, whatever is shown
        from .ui_fonts import MONO_FAMILY
        # (a word wraps only at its smallest size, word_font: one line at the largest, or two at the smallest)
        word_room = max(self.tk_font(MONO_FAMILY, self.unit * 9).metrics('linespace'),
                        2 * self.tk_font(MONO_FAMILY, self.unit * 7).metrics('linespace'),
                        2 * self.tk_font(self.font, self.unit * 6).metrics('linespace'))
        self.caption_line = self.tk_font(self.font, 9, points=True).metrics('linespace')
        self.word_room = word_room
        self.caption_lines = 3
        self.configure(height=self.room_height())
        self.picture = None
        self.state_ = dict(look='grey', icon='wait', text='', caption='')
        self.focused = False
        for event in ('<Return>', '<KP_Enter>', '<space>'):
            self.bind(event, lambda e: self.press())
        self.bind('<Button-1>', self.click)
        self.bind('<FocusIn>', lambda e: self.focus_changed(True))
        self.bind('<FocusOut>', lambda e: self.focus_changed(False))
        self.draw()

    def room_height(self):
        return self.margin + self.d + self.unit + self.word_room + 6 + self.caption_lines * self.caption_line + 4

    def set_caption_lines(self, lines):
        """The caption's reserved lines: three, or two when something stands right under the button (the room's
        « Reconvertir en … », whose caption is one or two lines: interface review, 7 Dec 2026)."""
        if lines != self.caption_lines:
            self.caption_lines = lines
            self.configure(height=self.room_height())
            self.draw()

    @property
    def pressable(self):
        return self.state_['look'] in PRESSABLE

    def click(self, event):
        centre = self.margin + self.d / 2
        if (event.x - int(self['width']) / 2) ** 2 + (event.y - centre) ** 2 <= (self.d * 20 / PIXEL_GRID) ** 2:
            self.focus_set()
            self.press()

    def press(self):
        if self.pressable and self.command is not None:
            self.command()

    def focus_changed(self, focused):
        if focused != self.focused:
            self.focused = focused
            self.draw()

    def set(self, *, look, icon, text, caption=''):
        new = dict(look=look, icon=icon, text=text, caption=caption)
        if new != self.state_:
            self.state_ = new
            self.draw()

    def tk_font(self, family, size, points=False):
        from tkinter import font as tkfont
        key = (family, size, points)
        if key not in self.fonts:
            self.fonts[key] = tkfont.Font(root=self, family=family, size=size if points else -size,
                                          weight='normal' if points else 'bold')
        return self.fonts[key]

    def word_font(self, word):
        """The word's font: the pixel font (Latin) or the window's (other scripts), one size smaller at a time until the word
        holds on one line (the interface specialist, 7 Dec 2026: « JE SUIS PRÊT » ran into the caption); it wraps only below."""
        from .ui_fonts import MONO_FAMILY
        family, sizes = (MONO_FAMILY, (9, 8, 7)) if latin(word) else (self.font, (7, 6))
        room = self.caption_width - 8
        for size in sizes:
            font = self.tk_font(family, self.unit * size)
            if font.measure(word) <= room:
                return font
        return font

    def draw(self):
        from .themes import PALETTE
        self.delete('all')
        look, icon, text, caption = (self.state_[k] for k in ('look', 'icon', 'text', 'caption'))
        width = int(self['width'])
        self.picture = ImageTk.PhotoImage(pixel_face(self.unit, look, icon, self.bg, self.focused), master=self)
        cx = width // 2
        self.create_image(cx, self.margin, image=self.picture, anchor='n')
        _face, _ink, word_colour = state_colours(look)
        word = shown_word(text)
        top = self.margin + self.d + self.unit
        self.create_text(cx, top, text=word, fill=word_colour, font=self.word_font(word), width=self.caption_width - 8,
                         justify='center', anchor='n', tags=('label',))
        below = self.bbox('label')
        self.create_text(cx, (below[3] if below else top) + 6, text=caption, fill=self.caption_colour or PALETTE['muted'],
                         font=self.tk_font(self.font, 9, points=True), width=self.caption_width - 8, justify='center',
                         anchor='n', tags=('caption',))
        # the reserved lines at most (three, or two): a longer one (a check's detail) is cut at a word, or at a character in a
        # script without spaces (Japanese, Chinese), with « … »
        words, joiner = (caption.split(), ' ') if ' ' in caption.strip() else (list(caption), '')
        while len(words) > 1 and self.bbox('caption')[3] - self.bbox('caption')[1] > self.caption_lines * self.caption_line + 2:
            words.pop()
            self.itemconfigure('caption', text=joiner.join(words) + joiner + '…')
        self.configure(cursor='hand2' if self.pressable else '')

    def texts(self):
        """(label, caption) as drawn (tests)."""
        return self.itemcget('label', 'text'), self.itemcget('caption', 'text')


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


def _paint(window, background):
    try:
        if not window.winfo_exists():
            return False
        window.update_idletasks()
        fallback = background or window.cget('bg')
        for widget in _descendants(window):
            if isinstance(widget, tk.Canvas):
                option = widget.configure('background')      # (name, db name, db class, default, current)
                if str(option[4]) == str(option[3]):         # still the toolkit's own grey: an undrawn area would show it
                    widget.configure(bg=fallback)
                if hasattr(widget, 'draw'):
                    widget.draw()
            elif isinstance(widget, ttk.Frame):
                widget.event_generate('<<ThemeChanged>>')      # a ttk card lays its picture out again at its new size
    except tk.TclError:
        return False
    window._repaints = getattr(window, '_repaints', 0) + 1
    return True


def repaint(window, background=None):
    """Make `window` compute its geometry and paint every card again, now and once more when Tk is idle. A window that grows
    or shrinks when a card is packed or removed can show stale server memory in the area it moved into (XWayland, seen on
    Bazzite); this gives the area its geometry before anything is drawn and redraws the pictures at the new size. Every canvas
    keeps an explicit background (`background`, else the window's own), so an area it has not drawn is the panel colour."""
    if not _paint(window, background) or getattr(window, '_repaint_pending', False):
        return
    window._repaint_pending = True

    def again():
        window._repaint_pending = False
        _paint(window, background)
    if tk_later.later(window, 'idle', again) is None:
        window._repaint_pending = False
