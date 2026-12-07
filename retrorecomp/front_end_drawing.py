"""How the front-end is laid out and drawn (front_end_view.py): the wall of covers and its columns, the
on-screen keyboard, each tile and its placeholder, the shelves' tabs and the tools, the badge, the pills and the details
of the chosen game. A mixin of `FrontEndView`. Interface module: no game reads it."""

from __future__ import annotations

import time

from PIL import Image, ImageTk

from . import gui_icons, themes
from .themes import PALETTE as COLORS
from .compiled_games_view import stars
from .front_end import (DEFAULT_ASPECT, FOCUS_GROWTH, KEYBOARD, MAX_COLUMNS, MIN_COLUMNS, carousel, clamp_lines, fit,
                        game_key, grid, step_columns)
from .front_end_common import (BADGE_SPIN_MS, BADGE_IDLE_MS, BADGE_STEP, BADGE_DONE_S, search_limit_returns,
                               KEEP_PHOTOS, FAVORITES, SEARCH, rounded)


CHORD = '&'          # in a footer hint's glyphs: the buttons around it are pressed together (drawn as « + »)


class FrontEndDrawing:
    """The layout and drawing of `FrontEndView`."""

    # ---- layout and drawing
    def relayout(self, reload=False):
        width = max(1, self.wall.winfo_width())
        shelf = self.shelf_id()
        aspect = self.aspects.get(shelf) or DEFAULT_ASPECT
        line = self.font_title.metrics('linespace')
        layout = grid(width, aspect, self.scale, line, self.memory.columns.get(shelf))
        changed = layout != self.layout
        self.layout = layout
        self.wall.configure(scrollregion=(0, 0, width, max(layout.height(len(self.games)), self.wall.winfo_height())))
        if changed or reload:
            self.request_covers(reset=changed)
        self.draw_wall()
        self.draw_details()
        if changed:
            self.draw_tabs()

    def change_columns(self, change):
        """More (+1) or fewer (-1) covers per row, for the console shown only; remembered."""
        if not self.shelves or not self.layout or self.menu_items is not None:
            return
        system = self.shelf_id()
        columns = step_columns(self.layout.columns, change)
        if columns == self.layout.columns:
            return
        self.memory.columns[system] = columns
        self.memory.save()
        self.relayout()
        self.see(self.focus_index)
        self.draw_wall()

    def visible_range(self):
        top = self.wall.canvasy(0)
        return self.layout.visible(top, self.wall.winfo_height(), len(self.games))

    def request_covers(self, reset=False):
        if not self.layout or not self.games:
            return
        shown = self.visible_range()
        around = list(shown) + [i for i in range(len(self.games)) if i not in shown]
        self.loader.want([self.games[i] for i in around], (self.layout.cover_width, self.layout.cover_height),
                         reset=reset)

    def draw_wall(self):
        canvas = self.wall
        canvas.delete('tile')
        if not self.layout:
            return
        if not self.games:
            shelf = self.shelf_id()
            message = (self.tr('front_end_empty') if not self.all_games
                       else self.tr('front_end_favorites_empty') if shelf == FAVORITES
                       else self.tr('front_end_search_hint') if not self.query.strip()
                       else self.tr('front_end_search_none', query=self.query.strip()))
            canvas.create_text(canvas.winfo_width() // 2, canvas.canvasy(0) + canvas.winfo_height() // (4 if self.editing
                               else 2), text=message, fill=COLORS['muted'], font=self.font_tab,
                               width=canvas.winfo_width() - 80, justify='center', tags='tile')
        focused = None
        for index in self.visible_range():
            if index == self.focus_index:
                focused = index
                continue
            self.draw_tile(index, False)
        if focused is not None:
            self.draw_tile(focused, not self.editing)
        if self.editing:
            self.draw_keyboard()
        if self.menu_items is not None:
            self.draw_menu()

    def keyboard_geometry(self):
        canvas = self.wall
        cell_w, cell_h, pad = self.px(46), self.px(40), self.px(14)
        width = cell_w * len(KEYBOARD[0]) + pad * 2
        height = cell_h * len(KEYBOARD) + pad * 2 + self.px(34)
        left = (canvas.winfo_width() - width) // 2
        top = canvas.canvasy(0) + canvas.winfo_height() - height - self.px(16)
        return left, top, width, height, cell_w, cell_h, pad

    def draw_keyboard(self):
        """The search's keyboard, at the bottom of the wall: the gamepad moves on it, the mouse clicks it, and a
        real keyboard just types."""
        canvas = self.wall
        left, top, width, height, cell_w, cell_h, pad = self.keyboard_geometry()
        canvas.create_rectangle(left + 6, top + 6, left + width + 6, top + height + 6, fill='#0f0f0f', outline='',
                                tags='tile')
        canvas.create_rectangle(left, top, left + width, top + height, fill=COLORS['panel'], outline=COLORS['gold'],
                                width=self.px(2), tags='tile')
        text = self.query or self.tr('front_end_search_hint')
        shown = clamp_lines(self.font_tab, text, width - pad * 2 - self.px(90), 1)[0]
        canvas.create_text(left + pad, top + pad + self.px(8), text=shown, anchor='w', font=self.font_tab,
                           fill=COLORS['gold_hover'] if self.query else COLORS['disabled'], tags='tile')
        if self.query:
            caret = left + pad + self.font_tab.measure(shown) + self.px(3)
            canvas.create_line(caret, top + pad - self.px(2), caret, top + pad + self.px(18), fill=COLORS['gold'],
                               width=self.px(2), tags='tile')
        canvas.create_text(left + width - pad, top + pad + self.px(8), anchor='e', font=self.font_title,
                           text=self.tr('games_count', count=len(self.games)), fill=COLORS['muted'], tags='tile')
        self.kb_boxes = []
        chosen = KEYBOARD[self.kb[0]][self.kb[1]]
        y = top + pad + self.px(34)
        for row, keys in enumerate(KEYBOARD):
            column = 0
            while column < len(keys):
                key = keys[column]
                span = 1
                while column + span < len(keys) and keys[column + span] == key:
                    span += 1
                x0, x1 = left + pad + column * cell_w + 2, left + pad + (column + span) * cell_w - 2
                active = row == self.kb[0] and key == chosen
                rounded(canvas, x0, y + 2, x1, y + cell_h - 2, self.px(7), tags='tile',
                        fill=COLORS['selected'] if active else COLORS['button'],
                        outline=COLORS['gold'] if active else COLORS['subtle_border'])
                color = COLORS['gold_hover'] if active else COLORS['text']
                cx, cy, unit = (x0 + x1) // 2, y + cell_h // 2, self.px(5)
                if key == 'space':
                    canvas.create_line(cx - unit * 3, cy - unit // 2, cx - unit * 3, cy + unit, cx + unit * 3, cy + unit,
                                       cx + unit * 3, cy - unit // 2, fill=color, width=self.px(2), tags='tile')
                elif key == 'delete':
                    canvas.create_line(cx + unit * 2, cy, cx - unit * 2, cy, fill=color, width=self.px(2), tags='tile')
                    canvas.create_line(cx - unit, cy - unit, cx - unit * 2, cy, cx - unit, cy + unit, fill=color,
                                       width=self.px(2), tags='tile')
                else:
                    canvas.create_text(cx, cy, text='OK' if key == 'done' else key, font=self.font_tab_bold
                                       if key == 'done' else self.font_tab, fill=color, tags='tile')
                self.kb_boxes.append((x0, y, x1, y + cell_h, row, column))
                column += span
            y += cell_h

    def keyboard_hit(self, x, y):
        y = self.wall.canvasy(y)
        for x0, y0, x1, y1, row, column in getattr(self, 'kb_boxes', []):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return row, column
        return None

    def draw_tile(self, index, focus):
        canvas, layout, game = self.wall, self.layout, self.games[index]
        key = game_key(game)
        x, y = layout.origin(index)
        x += layout.gap // 2
        width, height = layout.cover_width, layout.cover_height
        if focus:
            grown_w, grown_h = round(width * FOCUS_GROWTH), round(height * FOCUS_GROWTH)
            x -= (grown_w - width) // 2
            y -= grown_h - height
            width, height = grown_w, grown_h
        bottom = y + height
        thumbnail = self.thumbnails.get(key)
        if thumbnail is not None:
            self.thumbnails.move_to_end(key)
            size = fit(thumbnail.size, (width, height))
            photo = self.photo(key, thumbnail, size)
            left = x + (width - size[0]) // 2
            canvas.create_image(left, bottom, image=photo, anchor='sw', tags='tile')
            box = (left, bottom - size[1], left + size[0], bottom)
        elif key in self.no_cover:
            box = (x, y, x + width, bottom)
            self.placeholder(game, box, focus)
        else:
            box = (x, y, x + width, bottom)
            canvas.create_rectangle(*box, fill=COLORS['field'], outline=COLORS['subtle_border'], tags='tile')
        if key in self.selected:
            # A chosen game: dimmed a little, a gold frame and a check mark in its corner.
            canvas.create_rectangle(*box, outline=COLORS['gold_hover'], width=self.px(3), tags='tile')
            r = self.px(11)
            cx, cy = box[0] + r + self.px(4), box[1] + r + self.px(4)
            canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=COLORS['gold'], outline=COLORS['gold_text'],
                               width=self.px(1.5), tags='tile')
            canvas.create_line(cx - r * 0.45, cy, cx - r * 0.1, cy + r * 0.4, cx + r * 0.5, cy - r * 0.35,
                               fill=COLORS['gold_text'], width=self.px(2.5), tags='tile')
        if focus:
            pad = self.px(4)
            canvas.create_rectangle(box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad, outline=COLORS['gold'],
                                    width=self.px(3), tags='tile')
        if game.favorite:
            canvas.create_text(box[2] - self.px(6), box[1] + self.px(4), text='★', anchor='ne',
                               fill=COLORS['gold'], font=self.font_tab_bold, tags='tile')
        if not layout.title_lines:
            return
        font = self.font_focus if focus else self.font_title
        lines = clamp_lines(font, game.title, layout.cover_width + layout.gap // 2, layout.title_lines)
        canvas.create_text(layout.origin(index)[0] + layout.tile_width // 2,
                           layout.origin(index)[1] + layout.cover_height + self.px(10) + (self.px(4) if focus else 0),
                           text='\n'.join(lines), anchor='n', justify='center', font=font,
                           fill=COLORS['gold_hover'] if focus else COLORS['text'], tags='tile')

    def placeholder(self, game, box, focus):
        canvas = self.wall
        canvas.create_rectangle(*box, fill=COLORS['panel'], outline=COLORS['subtle_border'], tags='tile')
        x0, y0, x1, y1 = box
        inner = x1 - x0 - self.px(16)
        system = self.console_names.get(game.system, '')
        canvas.create_text((x0 + x1) // 2, y0 + self.px(12), text=system.upper(), anchor='n', fill=COLORS['gold'],
                           font=self.font_small, width=inner, justify='center', tags='tile')
        lines = clamp_lines(self.font_tab_bold, game.title, inner, 4)
        canvas.create_text((x0 + x1) // 2, (y0 + y1) // 2, text='\n'.join(lines), fill=COLORS['text'],
                           font=self.font_tab_bold, justify='center', tags='tile')
        canvas.create_text((x0 + x1) // 2, y1 - self.px(12), text='+ ' + self.tr('front_end_add_cover'), anchor='s',
                           fill=COLORS['gold_hover'] if focus else COLORS['muted'], font=self.font_small,
                           width=inner, justify='center', tags='tile')

    def forget_photos(self, key):
        """Drop the Tk pictures made from `key`'s thumbnail: a new thumbnail (a larger box, a new cover) would else be
        shown through a picture of the same size made from the old one, a smaller one stretched (the blurred covers
        that a click made sharp, 20 Nov 2026: the focused tile, larger, was the only one drawn again)."""
        for name in [name for name in self.photos if name[0] == key]:
            del self.photos[name]

    def photo(self, key, thumbnail, size):
        name = (key, *size)
        photo = self.photos.get(name)
        if photo is None:
            image = thumbnail if thumbnail.size == size else thumbnail.resize(size, Image.Resampling.BILINEAR)
            photo = self.photos[name] = ImageTk.PhotoImage(image, master=self)
            while len(self.photos) > KEEP_PHOTOS:
                self.photos.popitem(last=False)
        else:
            self.photos.move_to_end(name)
        return photo

    def entry_width(self, index, chosen):
        entry, games = self.shelves[index]
        font = self.font_chosen if chosen else self.font_strip
        icon = self.cx(20) if entry.id in (FAVORITES, SEARCH) else 0
        caret = self.cx(6) if entry.id == SEARCH and self.editing else 0
        return icon + font.measure(self.entry_label(entry)) + caret + self.font_count.measure(f'  {len(games)}')

    def entry_label(self, entry):
        """A console by the label every list of the window shows (console_menu.menu_label: « PlayStation », « Amiga 500 »)."""
        from .console_menu import MENU_LABELS
        return (self.query or entry.name) if entry.id == SEARCH else MENU_LABELS.get(entry.id, entry.name)

    def draw_entry(self, x, middle, index, distance):
        """One entry of the strip from `x`: its picture (favourites, search), its name and its number of games."""
        canvas = self.tabs
        entry, games = self.shelves[index]
        chosen = distance == 0
        font = self.font_chosen if chosen else self.font_strip
        color = (COLORS['gold_hover'] if chosen else COLORS['muted'] if distance == 1 else '#8f8f8f' if distance == 2
                 else COLORS['disabled'])
        if entry.id == FAVORITES:
            self.icon('star', self.cx(14), color, x + self.cx(7), middle)
            x += self.cx(20)
        elif entry.id == SEARCH:
            self.draw_loupe(x + self.cx(7), middle, color)
            x += self.cx(20)
        label = self.entry_label(entry)
        canvas.create_text(x, middle, text=label, anchor='w', font=font, fill=color)
        x += font.measure(label)
        if entry.id == SEARCH and self.editing and chosen:
            canvas.create_line(x + self.cx(3), middle - self.cx(8), x + self.cx(3), middle + self.cx(8),
                               fill=COLORS['gold'], width=self.cx(2))
            x += self.cx(6)
        canvas.create_text(x, middle + self.cx(1), text=f'  {len(games)}', anchor='w', font=self.font_count,
                           fill=COLORS['gold'] if chosen else COLORS['disabled'])

    def draw_loupe(self, x, y, color, canvas=None, tags=()):
        self.icon('loupe', self.cx(16), color, x, y, tags, canvas)

    def icon(self, kind, size, color, x, y, tags=(), canvas=None):
        """The smooth picture of `kind` (gui_icons.PICTURES: star, star_outline, loupe, refresh) drawn for the size nearest
        `size`, in `color`, centred on (x, y)."""
        name = gui_icons.sized(kind, size)
        picture = self.pixel(('icon', name, color), lambda: gui_icons.pixel_picture(self, name, color))
        (canvas or self.tabs).create_image(x, y, image=picture, anchor='center', tags=tags)

    def draw_tabs(self):
        """The strip: the chosen entry stays in the middle and the band of consoles slides under it (LB / RB, a
        click on a name); right of it the favourites, the search, the covers per row and the full screen."""
        canvas = self.tabs
        canvas.delete('all')
        width, height = canvas.winfo_width(), int(canvas['height'])
        middle = height // 2 - self.cx(1)
        tools_left = self.draw_tools(width, middle)
        self.tab_boxes = []
        canvas.create_line(0, height - 1, width, height - 1, fill=COLORS['subtle_border'])
        if not self.shelves:
            return
        glyph = self.cx(30)
        zone_left, zone_right = glyph + self.cx(10), tools_left - glyph - self.cx(18)
        # The middle of the screen, not of the room left by the buttons: the chosen entry sits under the eye.
        centre = min(width // 2, zone_right - self.entry_width(self.shelf, True) // 2) + round(self.strip.offset)
        spacing = self.cx(30)
        size = self.entry_width(self.shelf, True)
        x = centre - size // 2
        self.draw_entry(x, middle, self.shelf, 0)
        canvas.create_rectangle(x, height - self.cx(5), x + size, height - self.cx(2), fill=COLORS['gold'], outline='')
        self.tab_boxes.append((x, x + size, self.shelf))
        left, right = carousel(len(self.shelves), self.shelf)
        edge = x + size + spacing
        for distance, index in enumerate(right, 1):
            size = self.entry_width(index, False)
            if edge + size > zone_right:
                break
            self.draw_entry(edge, middle, index, distance)
            self.tab_boxes.append((edge, edge + size, index))
            edge += size + spacing
        edge = x - spacing
        for distance, index in enumerate(left, 1):
            size = self.entry_width(index, False)
            if edge - size < zone_left:
                break
            self.draw_entry(edge - size, middle, index, distance)
            self.tab_boxes.append((edge - size, edge, index))
            edge -= size + spacing
        self.pill(canvas, 0, middle, 'LB')
        self.pill(canvas, zone_right + self.cx(8), middle, 'RB')

    def draw_tools(self, right, middle):
        """Right of the strip, one family of round buttons: scan (↻), favourites, search, covers per row (minus, the
        number, plus) and full screen. Returns where they start."""
        canvas = self.tabs
        height, gap, radius = self.cx(26), self.cx(7), self.cx(9)
        top, bottom = middle - height // 2, middle + height - height // 2
        self.tool_boxes = []

        def chip(x0, x1, name, active=False):
            hover = self.hover_tool == name
            rounded(canvas, x0, top, x1, bottom, radius, tags=('tool_' + name,),
                    fill=COLORS['selected'] if active else COLORS['hover'] if hover else COLORS['button'],
                    outline=COLORS['gold'] if active or hover else COLORS['subtle_border'])
            self.tool_boxes.append((x0, x1, name))
            return COLORS['gold_hover'] if active else COLORS['text']

        icon_w = self.cx(34)
        full = getattr(self.owner, 'front_end_fullscreen', False)
        # Full screen: four corners pointing out; back to the window: pointing in.
        x1 = right
        x0 = x1 - icon_w
        color = chip(x0, x1, 'screen')
        cx, cy, far, arm, line = (x0 + x1) // 2, middle, self.cx(6), self.cx(4), self.cx(2)
        for sx in (-1, 1):
            for sy in (-1, 1):
                if full:
                    near = self.cx(2)
                    points = (cx + sx * near, cy + sy * (near + arm), cx + sx * near, cy + sy * near,
                              cx + sx * (near + arm), cy + sy * near)
                else:
                    points = (cx + sx * far, cy + sy * (far - arm), cx + sx * far, cy + sy * far,
                              cx + sx * (far - arm), cy + sy * far)
                canvas.create_line(*points, fill=color, width=line, tags=('tool_screen',))
        # Covers per row: one pill, minus | a small grid and the number | plus.
        x1 = x0 - gap
        side = self.cx(26)
        columns = self.layout.columns if self.layout else 0
        number = str(columns)
        inner = self.cx(18) + self.font_strip_bold.measure(number) + self.cx(10)
        x0 = x1 - side * 2 - inner
        hover = self.hover_tool in ('fewer', 'more', 'count')
        rounded(canvas, x0, top, x1, bottom, radius, fill=COLORS['button'], tags=('tool_count',),
                outline=COLORS['gold'] if hover else COLORS['subtle_border'])
        for name, a, b in (('fewer', x0, x0 + side), ('more', x1 - side, x1)):
            if self.hover_tool == name:
                rounded(canvas, a + 2, top + 2, b - 2, bottom - 2, radius - 2, fill=COLORS['hover'], outline='',
                        tags=('tool_' + name,))
            enabled = columns > MIN_COLUMNS if name == 'fewer' else columns < MAX_COLUMNS
            color = COLORS['text'] if enabled else COLORS['disabled']
            centre, half = (a + b) // 2, self.cx(4)
            canvas.create_line(centre - half, middle, centre + half + 1, middle, fill=color, width=self.cx(2),
                               tags=('tool_' + name,))
            if name == 'more':
                canvas.create_line(centre, middle - half, centre, middle + half + 1, fill=color, width=self.cx(2),
                                   tags=('tool_' + name,))
            # A clear zone over the whole side, so the hint and the click do not depend on hitting the thin sign.
            canvas.create_rectangle(a, top, b, bottom, fill='', outline='', tags=('tool_' + name,))
            self.tool_boxes.append((a, b, name))
        gx, cell = x0 + side + self.cx(3), self.cx(4)
        for row in (0, 1):
            for column in (0, 1):
                canvas.create_rectangle(gx + column * (cell + 2), middle - cell - 1 + row * (cell + 2),
                                        gx + column * (cell + 2) + cell, middle - 1 + row * (cell + 2),
                                        fill=COLORS['gold'], outline='', tags=('tool_count',))
        canvas.create_text(gx + self.cx(16), middle, text=number, anchor='w', font=self.font_strip_bold,
                           fill=COLORS['text'], tags=('tool_count',))
        # The search, then the favourites.
        x1 = x0 - gap
        x0 = x1 - icon_w
        color = chip(x0, x1, 'search', self.search_open)
        self.draw_loupe((x0 + x1) // 2, middle, color, tags=('tool_search',))
        x1 = x0 - gap
        x0 = x1 - icon_w
        active = self.shelf_id() == FAVORITES
        color = chip(x0, x1, 'favorites', active)
        # The star (29 Nov 2026): its outline, solid in the accent while the favourites are shown.
        self.icon('star' if active else 'star_outline', self.cx(16), COLORS['gold'] if active else color, (x0 + x1) // 2,
                  middle, tags=('tool_favorites',))
        # Compiled Games' Scan (its ↻), the whole library and its covers read again; lit while it runs.
        x1 = x0 - gap
        x0 = x1 - icon_w
        view = getattr(self.owner, 'compiled_view', None)
        color = chip(x0, x1, 'scan', bool(getattr(view, 'running', False)))
        self.icon('refresh', self.cx(16), color, (x0 + x1) // 2, middle, tags=('tool_scan',))
        done = getattr(self, 'badge_count', 0) == 0 and time.monotonic() < getattr(self, 'badge_done_until', 0.0)
        if getattr(self, 'badge_count', 0) or done:
            x0 = self.draw_badge(x0 - gap, middle, height, done)
        return x0 - self.cx(4)

    def draw_badge(self, right, middle, size, done):
        """The recompilations' ring left of the tools: a gold arc that turns round their number, or a green tick once
        they are done. Returns its left edge."""
        canvas = self.tabs
        left, top = right - size, middle - size // 2
        box, width = (left + self.cx(2), top + self.cx(2), right - self.cx(2), top + size - self.cx(2)), self.cx(2)
        canvas.create_oval(*box, outline=COLORS['green'] if done else COLORS['subtle_border'], width=width,
                           tags=('tool_badge',))
        if done:
            cx, unit = (left + right) // 2, self.cx(1)
            canvas.create_line(cx - 5 * unit, middle, cx - unit, middle + 4 * unit, cx + 5 * unit, middle - 4 * unit,
                               fill=COLORS['green'], width=width, tags=('tool_badge',))
        else:
            canvas.create_arc(*box, start=self.badge_angle, extent=-100, style='arc', outline=COLORS['gold'],
                              width=width, tags=('tool_badge', 'badge_arc'))
            canvas.create_text((left + right) // 2, middle, text=str(self.badge_count), font=self.font_strip_bold,
                               fill=COLORS['text'], tags=('tool_badge',))
        return left

    def badge_tick(self):
        """Read the counter; redraw the strip when the ring appears, changes number or goes, and turn it meanwhile."""
        if not self.winfo_exists():
            return
        try:
            games = int(self.owner.queue_counts()[0])
        except Exception:
            games = 0
        now = time.monotonic()
        if games != self.badge_count:
            if games == 0 and self.badge_count:
                self.badge_done_until = now + BADGE_DONE_S
            elif games:
                self.badge_done_until = 0.0
            self.badge_count = games
            self.draw_tabs()
        elif self.badge_done_until and now >= self.badge_done_until:
            self.badge_done_until = 0.0
            self.draw_tabs()
        if games:
            self.badge_angle = (self.badge_angle - BADGE_STEP) % 360
            self.tabs.itemconfigure('badge_arc', start=self.badge_angle)
        self.later('badge', BADGE_SPIN_MS if games or self.badge_done_until else BADGE_IDLE_MS, self.badge_tick)

    def tool_at(self, x):
        return next((name for x0, x1, name in getattr(self, 'tool_boxes', []) if x0 <= x <= x1), None)

    def tab_motion(self, event):
        """The round button under the pointer lights up; a hand over what can be clicked."""
        inside = str(event.type) == 'Motion' or getattr(event.type, 'name', '') == 'Motion'
        tool = self.tool_at(event.x) if inside else None
        entry = inside and any(x0 <= event.x <= x1 for x0, x1, _ in getattr(self, 'tab_boxes', []))
        self.tabs.configure(cursor='hand2' if tool or entry else '')
        if tool != self.hover_tool:
            self.hover_tool = tool
            self.draw_tabs()

    def pill_size(self, text):
        """The width and height of the button `text` (see pill): the height even, so the button sits on the pixel grid."""
        height = self.cx(20) - self.cx(20) % 2
        measured = 0 if gui_icons.pad_label(text) is not None else self.font_glyph.measure(text)
        return gui_icons.pad_button_width(text, height, measured), height

    def pixel(self, key, make):
        """A drawn picture of the front-end, made once (`make()`) and kept: Tk drops a picture nobody holds."""
        picture = self.pixel_pictures.get(key)
        if picture is None:
            picture = self.pixel_pictures[key] = make()
        return picture

    def pill(self, canvas, x, y, text, color=None):
        """A gamepad button (gui_icons.pad_button, smooth, 29 Nov 2026): A, B, X and Y round in their colours, the
        shoulders, the triggers, View and Menu as pills with their letters or signs drawn as shapes; a keyboard key is the same
        pill with its (translated) name written over it. Its left edge at `x`, its middle at `y`; returns its width."""
        width, height = self.pill_size(text)
        fill = color or COLORS['border']
        # The letters: white on the coloured faces; on the plain pill the theme's text or background, whichever reads better.
        ink = gui_icons.PAD_INK if color else max((COLORS['text'], COLORS['background']),
                                                  key=lambda ink: themes.contrast_ratio(ink, fill))
        picture = self.pixel(('pad', text if gui_icons.pad_label(text) is not None else '', fill, ink, width, height),
                             lambda: gui_icons.pad_picture(self, text, fill, ink, height, width))
        canvas.create_image(x, y - height // 2, image=picture, anchor='nw')
        if gui_icons.pad_label(text) is None:
            canvas.create_text(x + width // 2, y, text=text, font=self.font_glyph, fill=ink)
        return width

    def draw_details(self):
        canvas = self.details
        canvas.delete('all')
        width, height = canvas.winfo_width(), int(canvas['height'])
        canvas.create_line(0, 0, width, 0, fill=COLORS['subtle_border'])
        game = self.focused()
        pads = self.controller is not None or self.force_pad_hints
        screen = 'front_end_windowed' if getattr(self.owner, 'front_end_fullscreen', False) else 'front_end_fullscreen'
        if self.editing and pads:
            hints = [(('A',), 'front_end_kb_type'), (('B',), 'front_end_cancel'), (('X',), 'front_end_kb_delete'),
                     (('Y',), 'front_end_key_space'), (('MENU',), 'front_end_kb_done')]
        elif self.editing:
            hints = [((self.tr('front_end_key_enter'),), 'front_end_kb_done'),
                     ((self.tr('front_end_key_escape'),), 'front_end_cancel')]
        elif pads:
            # X and Y together: the consoles menu (Q9), after the others (Arthur, 7 December 2026: « X+Y  Consoles »)
            hints = [(('A',), 'play'), (('B',), 'front_end_back'), (('X',), screen), (('Y',), 'front_end_actions'),
                     (('L2', 'R2'), 'front_end_density'), (('VIEW',), 'front_end_search'), (('X', CHORD, 'Y'), 'front_end_consoles')]
        else:
            hints = [((self.tr('front_end_key_enter'),), 'play'), ((self.tr('front_end_key_escape'),), 'front_end_back'),
                     (('F11',), screen), ((self.tr('front_end_key_space'),), 'front_end_actions'),
                     (('-', '+'), 'front_end_density'), (('Ctrl+F',), 'front_end_search')]
        colors = gui_icons.PAD_FACES
        x = width - self.cx(14)
        for glyphs, key in reversed(hints):
            label = self.tr(key)
            x -= self.font_hint.measure(label)
            canvas.create_text(x, height // 2, text=label, anchor='w', font=self.font_hint, fill=COLORS['muted'])
            x -= self.cx(6)
            for glyph in reversed(glyphs):
                if glyph == CHORD:              # buttons pressed together: a small « + » between their pills
                    plus = self.font_hint.measure('+')
                    canvas.create_text(x - plus, height // 2, text='+', anchor='w', font=self.font_hint, fill=COLORS['muted'])
                    x -= plus + self.cx(3)
                    continue
                size = self.pill_size(glyph)[0]
                self.pill(canvas, x - size, height // 2, glyph, colors.get(glyph))
                x -= size + self.cx(3)
            x -= self.cx(13)
            if CHORD in glyphs:        # the combination stands apart, against the right edge (Arthur, 7 December 2026)
                canvas.create_line(x + self.cx(4), height // 2 - self.cx(9), x + self.cx(4), height // 2 + self.cx(9),
                                   fill=COLORS['subtle_border'], tags='chord_gap')
                x -= self.cx(28)
        hints_left = x
        if not game:
            return
        order = self.tr('front_end_order_' + self.memory.order)
        played = self.memory.played.get(game_key(game))
        facts = [self.console_names.get(game.system, ''), self.played_text(played)]
        # The saved card, when there is one (Compiled Games' « Fetch details »): its year and developer.
        facts[1:1] = self.card_facts(game)
        if stars(game.level):
            facts.append(stars(game.level))
        if game.status == 'fallback':
            facts.append(self.tr('front_end_fallback'))
        facts.append(self.tr('front_end_sorted', order=order))
        if self.searching:
            text = self.tr('front_end_searching', done=self.searching[0], total=self.searching[1])
            if self.search_queue:
                text += ' · ' + self.tr('front_end_search_waiting', count=len(self.search_queue))
            facts.insert(0, text)
        elif getattr(self, 'search_result', None):
            facts.insert(0, self.tr('front_end_search_done', found=self.search_result[2], total=self.search_result[1]))
        if self.searching or getattr(self, 'search_result', None):
            # GitHub's hourly limit spent: the libretro catalogues wait, so say when to search again instead of « not found ».
            returns = search_limit_returns()
            if returns:
                facts.insert(1, self.tr('front_end_search_later', time=time.strftime('%H:%M', time.localtime(returns))))
        if self.selected:
            facts.insert(0, self.tr('front_end_selected', count=len(self.selected)))
        left = self.cx(16)
        room = max(40, hints_left - left - self.cx(20))
        title = clamp_lines(self.font_detail, game.title, room, 1)[0]
        canvas.create_text(left, height // 2 - self.cx(8), text=title, anchor='w', font=self.font_detail,
                           fill=COLORS['text'])
        canvas.create_text(left, height // 2 + self.cx(10), text=clamp_lines(self.font_hint, '  ·  '.join(facts),
                           room, 1)[0], anchor='w', font=self.font_hint, fill=COLORS['muted'])

    def card_facts(self, game):
        try:
            data = self.cards.metadata(game, self.owner.language)
        except (OSError, ValueError):
            return []
        release = str(data.get('release') or '')[:4]
        return [value for value in (release if release.isdigit() else '', str(data.get('developer') or '')) if value]

    def played_text(self, stamp):
        if not stamp:
            return self.tr('front_end_never_played')
        days = int((time.time() - stamp) // 86400)
        if days <= 0:
            return self.tr('front_end_played_today')
        if days == 1:
            return self.tr('front_end_played_yesterday')
        return self.tr('front_end_played_days', days=days)
