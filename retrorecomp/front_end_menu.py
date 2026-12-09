"""The front-end's actions menu (Y, Space, a right click): how it is laid out, drawn, moved through and clicked.
A mixin of front_end_view.FrontEndView, which builds the menu's rows (actions()) and its questions.

Two styles, chosen in Options (`front_end_menu`), sharing the box, the note, the marks and the moves:
- « Wheel » (the default), like the console strip at the top: the chosen row stays in the middle of the panel and the
  list slides under it (front_end.Glide, the strip's own easing), the rows fading toward the edges. Its ends are
  padded, so the first and the last row reach the middle too.
- « Whole list »: every row at once, the spacing then the text shrinking to fit the wall (front_end.menu_rows); a list
  still too long scrolls with the chosen row in view (front_end.menu_window).
A question (« Leave the front-end? ») is always a plain list: two or three rows that always fit."""
from __future__ import annotations

from collections import namedtuple

from . import themes
from .front_end import Glide, Notches, clamp_lines, menu_fade, menu_rows, menu_slots, menu_window
from .themes import PALETTE as COLORS

# The menu's box and rows. `first` is the row drawn in the top slot (negative at the padded top of a wheel), `visible`
# the slots, `half` the slots each side of the middle one (None for a plain list), `hidden` the rows beyond the slots
# above and below.
MenuBox = namedtuple('MenuBox', 'left top width height line labels font rows_top first visible half hidden')


class ActionsMenu:
    """Needs from the view: wall (the canvas), menu_items, menu_index, menu_heading, px(), the fonts, tr(),
    menu_label(), menu_note(), focused(), selected, later(), accept() and close_menu()."""

    def menu_setup(self):
        self.menu_first, self.menu_visible, self.menu_line = 0, 0, 1
        self.menu_glide = Glide('menu_glide', self.later, self.winfo_exists, self.redraw_menu)
        self.menu_notches = Notches()

    def menu_centred(self):
        """The actions menu turns like a wheel unless the player chose the whole list (Options, `front_end_menu`); a
        question is always a plain list."""
        if self.menu_heading is not None:
            return False
        style = getattr(self.owner, 'front_end_menu', None)
        return getattr(style, 'get', lambda: style)() != 'list'

    # ---- layout
    def menu_measures(self, labels, heading, notes):
        """(width, frame) of a menu: the box's width from its longest text, and the room of the heading, the margin and
        the longest note wrapped to that width. Kept for the same texts and fonts: every frame of the slide asks again,
        and measuring each row's text every time cost about 45 ms a frame (Tk's text measure, about 1 ms a call)."""
        fonts = (self.font_tab, self.font_focus, self.font_title)
        notes = [self.tr(note) for note in notes]
        key = (tuple(labels), heading, tuple(notes), self.px(100),
               tuple((str(font), font.cget('family'), font.cget('size'), font.cget('weight')) for font in fonts))
        kept = getattr(self, '_menu_measured', None)
        if kept and kept[0] == key:
            return kept[1]
        width = max(max(self.font_tab.measure(label) for label in labels), self.font_focus.measure(heading),
                    self.px(160)) + self.px(56)
        frame = self.px(56)           # the heading above the rows, the margin below them
        if notes:
            # The room of the longest note, wrapped to the menu's width, kept still while the choice moves.
            lines = max(len(clamp_lines(self.font_title, note, width - self.px(40), 3)) for note in notes)
            frame += lines * self.font_title.metrics('linespace') + self.px(14)
        self._menu_measured = (key, (width, frame))
        return width, frame

    def menu_geometry(self):
        """The menu's box and rows (MenuBox). The wheel: the comfortable text, rows a little apart, as many slots as
        the wall holds (odd, at most MENU_SLOTS), and a mark strip above and below for the rows beyond them. A plain
        list follows the wall's height (front_end.menu_rows): its spacing shrinks, then its text down to a readable
        floor, and one still too long scrolls with the chosen row in view. Every row stays reachable."""
        canvas = self.wall
        labels = [self.menu_label(key) for key, _, _ in self.menu_items]
        heading = self.menu_heading or ''
        notes = [note for note in (self.menu_note(key) for key, _, _ in self.menu_items) if note]
        width, frame = self.menu_measures(labels, heading, notes)
        margin, mark = self.px(12), self.px(16)
        room = canvas.winfo_height() - 2 * margin - frame
        count = len(labels)
        if self.menu_centred():
            room -= 2 * mark
            font = self.font_tab
            line = font.metrics('linespace') + self.px(4)
            if room // line < 5:      # a very small window: the smaller text, more rows
                font = self.font_menu_small
                line = font.metrics('linespace') + self.px(4)
            visible = menu_slots(count, room, line)
            half = visible // 2
            first = self.menu_index - half
            hidden = (max(0, first), max(0, count - first - visible))
        else:
            fonts = (self.font_tab, self.font_menu_small)
            texts = [font.metrics('linespace') for font in fonts]
            choice, line, visible = menu_rows(count, room, texts, self.px(12), self.px(4))
            if visible >= count:
                mark = 0
            else:
                choice, line, visible = menu_rows(count, room - 2 * mark, texts, self.px(12), self.px(4))
            font, half = fonts[choice], None
            first = self.menu_first = menu_window(count, visible, self.menu_index, self.menu_first)
            hidden = (first, count - first - visible)
        self.menu_visible, self.menu_line = visible, line
        height = line * visible + frame + 2 * mark
        left = (canvas.winfo_width() - width) // 2
        top = canvas.canvasy(0) + max(margin, (canvas.winfo_height() - height) // 2)
        return MenuBox(left, top, width, height, line, labels, font, top + self.px(40) + mark, first, visible, half,
                       hidden)

    # ---- drawing
    def redraw_menu(self):
        """The menu alone, over the wall as it is: a frame of its slide, or a new choice (the covers stay)."""
        self.wall.delete('menu')
        if self.menu_items is not None:
            self.draw_menu()

    def draw_menu(self):
        canvas, box = self.wall, self.menu_geometry()
        left, top, width, height, line = box.left, box.top, box.width, box.height, box.line
        tags = ('tile', 'menu')
        canvas.create_rectangle(left + 6, top + 6, left + width + 6, top + height + 6, fill='#0f0f0f', outline='',
                                tags=tags)
        canvas.create_rectangle(left, top, left + width, top + height, fill=COLORS['panel'], outline=COLORS['gold'],
                                width=self.px(2), tags=tags)
        heading = self.menu_heading or (self.tr('front_end_selected', count=len(self.selected))
                                        if len(self.selected) > 1 else self.focused().title)
        title = clamp_lines(self.font_focus, heading, width - self.px(32), 1)[0]
        canvas.create_text(left + self.px(20), top + self.px(18), text=title, anchor='w', font=self.font_focus,
                           fill=COLORS['gold_hover'], tags=tags)
        rows_bottom = box.rows_top + line * box.visible
        if box.half is None:
            self.draw_menu_list(box)
        else:
            self.draw_menu_wheel(box)
        if box.half is not None or any(box.hidden):
            self.draw_menu_mark(left + width // 2, box.rows_top - self.px(8), -1, box.hidden[0])
            self.draw_menu_mark(left + width // 2, rows_bottom + self.px(8), 1, box.hidden[1])
            rows_bottom += self.px(16)
        note = self.menu_note(self.menu_items[self.menu_index][0])
        if note:
            canvas.create_text(left + self.px(20), rows_bottom + self.px(8), anchor='nw', font=self.font_title,
                               text='\n'.join(clamp_lines(self.font_title, self.tr(note), width - self.px(40), 3)),
                               fill=COLORS['muted'], tags=tags)

    def draw_menu_list(self, box):
        """A plain list: the rows shown, the chosen one on its band."""
        canvas, y = self.wall, box.rows_top
        for index in range(box.first, box.first + box.visible):
            key, _, enabled = self.menu_items[index]
            if index == self.menu_index:
                canvas.create_rectangle(box.left + self.px(8), y, box.left + box.width - self.px(8), y + box.line,
                                        fill=COLORS['selected'], outline='', tags=('tile', 'menu'))
            canvas.create_text(box.left + self.px(20), y + box.line // 2, text=box.labels[index], anchor='w',
                               font=box.font, fill=(COLORS['gold_hover'] if index == self.menu_index else COLORS['text'])
                               if enabled else COLORS['disabled'], tags=('tile', 'menu'))
            y += box.line

    def draw_menu_wheel(self, box):
        """The wheel: the band stays in the middle slot, the rows slide under it by the glide's offset and fade (and
        get a size smaller) away from it; a row half out of the slots is not drawn."""
        canvas, line, half = self.wall, box.line, box.half
        middle = box.rows_top + half * line
        canvas.create_rectangle(box.left + self.px(8), middle, box.left + box.width - self.px(8), middle + line,
                                fill=COLORS['selected'], outline='', tags=('tile', 'menu'))
        offset = self.menu_glide.offset
        low, high = box.rows_top - 1, box.rows_top + box.visible * line + 1
        far = self.font_menu_small if box.font is self.font_tab else self.font_title
        reach = half + 1 + int(abs(offset) // line)
        for index in range(max(0, self.menu_index - reach), min(len(self.menu_items), self.menu_index + reach + 1)):
            y = middle + (index - self.menu_index) * line + offset
            if y < low or y + line > high:
                continue
            distance = (y - middle) / line
            key, _, enabled = self.menu_items[index]
            if index == self.menu_index and abs(distance) < 0.5:
                colour = COLORS['gold_hover']
            else:
                colour = themes.mix(COLORS['panel'], COLORS['text'] if enabled else COLORS['disabled'],
                                    menu_fade(distance, half))
            canvas.create_text(box.left + self.px(20), round(y) + line // 2, text=box.labels[index], anchor='w',
                               font=box.font if abs(distance) < 1.5 else far, fill=colour, tags=('tile', 'menu'))

    def draw_menu_mark(self, x, y, direction, hidden):
        """« More rows this way »: a small triangle and the number of rows hidden there; nothing when there are none."""
        if not hidden:
            return
        half, tall = self.px(7), self.px(5)
        tip, base = y + direction * tall, y - direction * tall
        self.wall.create_polygon(x - half, base, x + half, base, x, tip, fill=COLORS['gold'], outline='',
                                 tags=('tile', 'menu'))
        self.wall.create_text(x + half + self.px(6), y, text=str(hidden), anchor='w', font=self.font_small,
                              fill=COLORS['muted'], tags=('tile', 'menu'))

    # ---- the pointer
    def menu_mark(self, x, y):
        """-1 or 1 for a click on the strip above or below the rows where rows are hidden that way, else 0."""
        box = self.menu_geometry()
        if not box.left <= x <= box.left + box.width:
            return 0
        y = self.wall.canvasy(y)
        if box.hidden[0] and box.rows_top - self.px(16) <= y < box.rows_top:
            return -1
        bottom = box.rows_top + box.line * box.visible
        return 1 if box.hidden[1] and bottom <= y < bottom + self.px(16) else 0

    def menu_hit(self, x, y):
        """The enabled row under the pointer (where it is drawn, mid-slide included), or None."""
        box = self.menu_geometry()
        y = self.wall.canvasy(y)
        if not (box.left <= x <= box.left + box.width and box.rows_top <= y < box.rows_top + box.line * box.visible):
            return None
        if box.half is None:
            index = box.first + int((y - box.rows_top) // box.line)
        else:
            middle = box.rows_top + box.half * box.line + self.menu_glide.offset
            index = self.menu_index + int((y - middle) // box.line)
        return index if 0 <= index < len(self.menu_items) and self.menu_items[index][2] else None

    def menu_inside(self, x, y):
        box = self.menu_geometry()
        y = self.wall.canvasy(y)
        return box.left <= x <= box.left + box.width and box.top <= y <= box.top + box.height

    def menu_click(self, x, y):
        """A click while the menu is open: a mark pages; on the wheel a row is chosen first, and the chosen row runs;
        on a question the row runs at once; outside the menu it closes; elsewhere in it, nothing."""
        mark = self.menu_mark(x, y)
        if mark:
            self.menu_page(mark)
            return
        hit = self.menu_hit(x, y)
        if hit is not None and (hit == self.menu_index or not self.menu_centred()):
            self.menu_index = hit
            self.accept()
        elif hit is not None:
            self.menu_go(hit)
        elif not self.menu_inside(x, y):
            self.close_menu()

    def menu_wheel(self, event):
        """The wheel over the open menu: a row a notch, like the arrows."""
        notches = self.menu_notches.take(event)
        for _ in range(abs(notches)):
            self.menu_step(1 if notches > 0 else -1)

    # ---- moving
    def menu_go(self, index):
        """Choose row `index`: the wheel slides to it (no further than just past its slots, so a long jump stays
        short), a list just shows it. Only the menu is drawn again, never the covers under it."""
        travel = index - self.menu_index
        self.menu_index = index
        if travel and self.menu_centred():
            reach = self.menu_visible // 2 + 1
            self.menu_glide.start(max(-reach, min(reach, travel)) * self.menu_line)
        self.redraw_menu()

    def menu_step(self, step):
        """Up / Down, the stick, a wheel notch: the next enabled row that way, round from one end to the other."""
        if not step:
            return
        count = len(self.menu_items)
        index = (self.menu_index + step) % count
        while not self.menu_items[index][2] and index != self.menu_index:
            index = (index + step) % count
        self.menu_go(index)

    def menu_select(self, index, direction):
        """Choose row `index`, or the nearest enabled one `direction` (1: down) from it, else the other way."""
        count = len(self.menu_items)
        index = min(max(index, 0), count - 1)
        for way in (direction or 1, -(direction or 1)):
            target = index
            while 0 <= target < count and not self.menu_items[target][2]:
                target += way
            if 0 <= target < count:
                self.menu_go(target)
                return

    def menu_page(self, direction):
        """Page Up / Down, LB / RB: the rows shown less one (half the wheel), so the last row seen stays in view."""
        step = max(1, self.menu_visible // 2 if self.menu_centred() else self.menu_visible - 1)
        self.menu_select(self.menu_index + direction * step, direction)

