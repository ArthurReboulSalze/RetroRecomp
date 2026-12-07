"""The front-end (retrorecomp/front_end.py, front_end_view.py): its consoles, order, grid, gamepad, memory, search and
favourites, and the view's behaviour in a hidden window (no ROM, no game, nothing written outside a temporary folder)."""
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from tests.tk_cleanup import release_tk
from unittest.mock import Mock

from retrorecomp import front_end as fe
from retrorecomp.compiled_games import Game
from retrorecomp.systems import available_profiles
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def game(title, system='sms', *, favorite=False, status='no_hints', modified=0):
    return Game(f'C:/games/{system}/{title}.exe', system, sha(system + title), title, status=status,
                favorite=favorite, modified=modified)


def pad_light_in(path):
    """[Manettes] pad_light of a settings file as a game reads it (Windows writes it in the file's own encoding)."""
    import configparser
    data = Path(path).read_bytes()
    text = data.decode('utf-16') if data[:2] in (b'\xff\xfe', b'\xfe\xff') else data.decode('utf-8')
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.read_string(text.lstrip('﻿'))
    return parser.get('Manettes', 'pad_light', fallback=None)


def mask(*names):
    value = 0
    for name in names:
        value |= 1 << fe.BUTTONS[name]
    return value


class Shelves(unittest.TestCase):
    def test_consoles_in_alphabetical_order_and_missing_games_left_out(self):
        # Arthur, 7 December 2026: every list of consoles the window shows is alphabetical (was the registry's order)
        from retrorecomp.console_menu import label_key
        profiles = available_profiles()
        games = [game('Sonic', 'md'), game('Alex Kidd', 'sms'), game('Gone', 'sms', status='missing'), game('Tetris', 'gb')]
        result = fe.shelves(games, profiles)
        names = [profile.name for profile, _ in result]
        self.assertEqual(names, sorted(names, key=label_key))
        self.assertEqual(len(names), 3)
        self.assertEqual({profile.id: [g.title for g in found] for profile, found in result},
                         {'sms': ['Alex Kidd'], 'md': ['Sonic'], 'gb': ['Tetris']})

    def test_orders(self):
        a, b, c = game('beta', modified=3), game('Alpha', modified=1), game('gamma', modified=2)
        played = {fe.game_key(c): 100.0, fe.game_key(a): 50.0}
        self.assertEqual([g.title for g in fe.sort_games([a, b, c], 'title', {})], ['Alpha', 'beta', 'gamma'])
        self.assertEqual([g.title for g in fe.sort_games([a, b, c], 'converted', {})], ['beta', 'gamma', 'Alpha'])
        # Last played first, then the never played ones by title.
        self.assertEqual([g.title for g in fe.sort_games([a, b, c], 'last_played', played)],
                         ['gamma', 'beta', 'Alpha'])

    def test_search_over_every_console_ignores_case_and_accents_and_needs_every_word(self):
        games = [game('Super Mario Land', 'gb'), game('Super Mario Bros', 'nes'), game('Pokémon Rouge', 'gb'),
                 game('Mario Kart', 'snes')]
        self.assertEqual([g.title for g in fe.search(games, 'MARIO')],
                         ['Super Mario Land', 'Super Mario Bros', 'Mario Kart'])
        self.assertEqual([g.title for g in fe.search(games, 'super  mario bros')], ['Super Mario Bros'])
        self.assertEqual([g.title for g in fe.search(games, 'pokemon')], ['Pokémon Rouge'])
        self.assertEqual(fe.search(games, '   '), [])

    def test_favorites(self):
        games = [game('A', favorite=True), game('B'), game('C', 'md', favorite=True)]
        self.assertEqual([g.title for g in fe.favorites(games)], ['A', 'C'])


class Geometry(unittest.TestCase):
    def test_cell_aspect_is_the_clamped_median(self):
        self.assertEqual(fe.cell_aspect([]), fe.DEFAULT_ASPECT)
        self.assertAlmostEqual(fe.cell_aspect([0.7, 0.71, 3.0]), 0.71)
        self.assertEqual(fe.cell_aspect([5.0, 4.0]), fe.ASPECT_RANGE[1])
        self.assertEqual(fe.cell_aspect([0.1, float('nan')]), fe.ASPECT_RANGE[0])

    def test_fit_never_distorts(self):
        self.assertEqual(fe.fit((400, 300), (200, 200)), (200, 150))
        self.assertEqual(fe.fit((300, 400), (200, 200)), (150, 200))
        self.assertEqual(fe.fit((0, 0), (20, 30)), (20, 30))

    def test_grid_columns_are_kept_between_the_bounds_and_titles_follow_the_cover_width(self):
        self.assertEqual(fe.grid(1100, 0.7, columns=2).columns, fe.MIN_COLUMNS)
        self.assertEqual(fe.grid(1100, 0.7, columns=40).columns, fe.MAX_COLUMNS)
        self.assertEqual(fe.MIN_COLUMNS, 4)
        wide = fe.grid(1100, 0.7, columns=4)
        narrow = fe.grid(1100, 0.7, columns=12)
        self.assertEqual(wide.title_lines, 2)
        self.assertLess(narrow.title_lines, 2)
        auto = fe.grid(1100, 0.7)
        self.assertTrue(fe.MIN_COLUMNS <= auto.columns <= fe.MAX_COLUMNS)
        # Room above the first row for the chosen cover's growth.
        self.assertGreaterEqual(auto.top, auto.margin + auto.cover_height * (fe.FOCUS_GROWTH - 1))

    def test_origin_visible_and_hit_agree(self):
        layout = fe.grid(1000, 0.7, columns=5)
        count = 23
        for index in (0, 4, 5, 22):
            x, y = layout.origin(index)
            self.assertEqual(layout.at(x + 5, y + 5, count), index)
            self.assertIn(index, layout.visible(y - 10, 50, count))
        self.assertIsNone(layout.at(0, 0, count))
        self.assertEqual(layout.rows(count), 5)

    def test_moves(self):
        # 10 games, 4 per row: rows 0-3, 4-7, 8-9.
        self.assertEqual(fe.move(3, 10, 4, dx=1), 4)            # right goes on to the next row
        self.assertEqual(fe.move(0, 10, 4, dx=-1), 0)
        self.assertEqual(fe.move(1, 10, 4, dy=-1), 1)           # nothing above the first row
        self.assertEqual(fe.move(6, 10, 4, dy=1), 9)            # the last row is short: its last game
        self.assertEqual(fe.move(9, 10, 4, dy=1), 9)
        self.assertEqual(fe.move(5, 10, 4, dy=-1), 1)
        self.assertEqual(fe.move(0, 0, 4, dx=1), 0)

    def test_step_columns(self):
        self.assertEqual(fe.step_columns(4, -1), 4)
        self.assertEqual(fe.step_columns(12, 1), 12)
        self.assertEqual(fe.step_columns(6, 1), 7)

    def test_carousel_shows_every_other_entry_once_around_the_chosen_one(self):
        for count in range(1, 16):
            for chosen in range(count):
                left, right = fe.carousel(count, chosen)
                self.assertNotIn(chosen, left + right)
                self.assertEqual(sorted(left + right), sorted(set(range(count)) - {chosen}))
                self.assertLessEqual(abs(len(right) - len(left)), 1)
        self.assertEqual(fe.carousel(5, 0), ([4, 3], [1, 2]))


    def test_menu_rows_shrink_the_space_then_the_text_then_scroll(self):
        # Room for all at the comfortable spacing: kept.
        self.assertEqual(fe.menu_rows(10, 1000, [32, 29], 19, 6), (0, 51, 10))
        # Less room: the spacing shrinks, never below its floor, the text unchanged.
        self.assertEqual(fe.menu_rows(21, 800, [32, 29], 19, 6), (0, 38, 21))
        # Less again: the smaller text, still every row.
        self.assertEqual(fe.menu_rows(21, 740, [32, 29], 19, 6), (1, 35, 21))
        # Not even at the floor: the smallest text at its least spacing, the rows that fit shown, the rest scroll.
        self.assertEqual(fe.menu_rows(21, 400, [32, 29], 19, 6), (1, 35, 11))
        # Never zero rows, whatever the room.
        self.assertEqual(fe.menu_rows(21, 0, [32, 29], 19, 6)[2], 1)
        self.assertEqual(fe.menu_rows(21, -50, [32, 29], 19, 6)[2], 1)

    def test_menu_window_keeps_the_choice_in_view_and_moves_no_more_than_it_must(self):
        self.assertEqual(fe.menu_window(5, 10, 4, 3), 0)          # everything shows: no scrolling
        for count, visible in ((21, 10), (21, 3), (8, 1), (8, 2)):
            first = 0
            for index in list(range(count)) + list(range(count - 1, -1, -1)) + [count - 1, 0]:
                new = fe.menu_window(count, visible, index, first)
                self.assertTrue(new <= index < new + visible, (count, visible, index, new))
                self.assertTrue(0 <= new <= count - visible)
                if 0 < index < count - 1 and visible >= 3:
                    self.assertTrue(new < index < new + visible - 1, 'a row of context around the choice')
                first = new
        # Moving down inside the window keeps it still; only the edge moves it, by one.
        self.assertEqual(fe.menu_window(21, 10, 5, 0), 0)
        self.assertEqual(fe.menu_window(21, 10, 9, 0), 1)
        # A wrap from the first row to the last shows the end of the menu.
        self.assertEqual(fe.menu_window(21, 10, 20, 0), 11)


    def test_menu_slots_are_odd_and_bounded(self):
        self.assertEqual(fe.menu_slots(21, 740, 38), 15)            # the cap
        self.assertEqual(fe.menu_slots(21, 400, 38), 9)             # 10 fit: odd, so 9
        self.assertEqual(fe.menu_slots(3, 1000, 38), 5)             # 2 * 3 - 1: an end row still reaches the middle
        self.assertEqual(fe.menu_slots(1, 1000, 38), 1)
        for room in range(-40, 900, 7):
            slots = fe.menu_slots(21, room, 38)
            self.assertEqual(slots % 2, 1)
            self.assertGreaterEqual(slots, 1)

    def test_menu_fade_is_whole_in_the_middle_and_a_third_at_the_edge(self):
        self.assertEqual(fe.menu_fade(0, 7), 1.0)
        self.assertEqual(fe.menu_fade(3, 0), 1.0)
        values = [fe.menu_fade(d / 4, 7) for d in range(0, 40)]
        self.assertEqual(values, sorted(values, reverse=True))      # less and less away from the middle
        self.assertAlmostEqual(fe.menu_fade(-2, 7), fe.menu_fade(2, 7))
        self.assertGreater(fe.menu_fade(1, 7), 0.95)                # the near rows stay clear
        self.assertAlmostEqual(fe.menu_fade(20, 7), 0.32)

    def test_glide_eases_to_nothing_and_redraws_each_frame(self):
        jobs, frames = [], []
        glide = fe.Glide('g', lambda name, delay, callback: jobs.append(callback) or len(jobs), lambda: True,
                         lambda: frames.append(glide.offset))
        glide.start(100)
        glide.start(-80)                         # a second start while it runs: the new distance, one timer
        self.assertEqual(len(jobs), 1)
        while jobs:
            jobs.pop(0)()
        self.assertEqual(glide.offset, 0.0)
        self.assertEqual(frames[0], -44.0)
        self.assertLess(len(frames), 12)         # a short slide: under 200 ms at 16 ms a frame
        glide.start(0)
        self.assertEqual(jobs, [])               # nothing to slide: no timer

    def test_notches_count_plain_and_fine_wheels(self):
        notches = fe.Notches()
        self.assertEqual(notches.take(SimpleNamespace(num=5, delta=0)), 1)
        self.assertEqual(notches.take(SimpleNamespace(num=4, delta=0)), -1)
        self.assertEqual(notches.take(SimpleNamespace(num=0, delta=-240)), 2)
        self.assertEqual([notches.take(SimpleNamespace(num=0, delta=-40)) for _ in range(3)], [0, 0, 1])
        self.assertEqual(notches.take(SimpleNamespace(num=0, delta=120)), -1)


class Keyboard(unittest.TestCase):
    def test_moves_wrap_and_wide_keys_are_one_stop(self):
        space = fe.KEYBOARD[3].index('space')
        self.assertEqual(fe.keyboard_move(3, space - 1, 1, 0), (3, space))
        self.assertEqual(fe.keyboard_move(3, space, 1, 0), (3, space + 2))      # past both cells of the space
        self.assertEqual(fe.keyboard_move(3, space + 2, -1, 0), (3, space + 1))
        self.assertEqual(fe.keyboard_move(0, 0, -1, 0), (0, len(fe.KEYBOARD[0]) - 1))
        self.assertEqual(fe.keyboard_move(0, 3, 0, -1), (len(fe.KEYBOARD) - 1, 3))

    def test_typing(self):
        self.assertEqual(fe.type_key('', 'space'), '')                          # no leading space
        self.assertEqual(fe.type_key('ma', 'R'), 'mar')
        self.assertEqual(fe.type_key('mar', 'delete'), 'ma')
        self.assertEqual(fe.type_key('', 'delete'), '')
        self.assertEqual(fe.type_key('x' * fe.MAX_QUERY, 'a'), 'x' * fe.MAX_QUERY)
        self.assertEqual(fe.type_key('a', 'done'), 'a')


class Gamepad(unittest.TestCase):
    def test_waits_for_rest_then_one_event_per_press(self):
        pad = fe.GridPad()
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 0.0), [])             # held when the view opened
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 0.1), [])
        self.assertEqual(pad.update([(0, 0, 0)], 0.2), [])                      # at rest: armed
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 0.3), ['a'])
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 0.4), [])             # held: once
        self.assertEqual(pad.update([(mask('b', 'l2'), 0, 0)], 0.5), ['b', 'l2'])
        self.assertEqual(pad.update([(mask('r2'), 0, 0), (mask('lb'), 0, 0)], 0.6), ['lb', 'r2'])

    def test_x_and_y_act_when_let_go_and_together_open_the_consoles_menu(self):
        # Arthur, 6 December 2026 (Q9): X and Y alone keep their jobs but on the release; both held together give one 'consoles' and
        # neither of them acts alone that time. A, B, LB, RB, L2, R2, Back and Start still act on the press.
        pad = fe.GridPad()
        pad.update([(0, 0, 0)], 0.0)                                             # armed
        self.assertEqual(pad.update([(mask('x'), 0, 0)], 0.1), [])                # a press does nothing yet
        self.assertEqual(pad.update([(mask('x'), 0, 0)], 0.2), [])
        self.assertEqual(pad.update([(0, 0, 0)], 0.3), ['x'])                     # the release acts
        self.assertEqual(pad.update([(mask('y'), 0, 0)], 0.4), [])
        self.assertEqual(pad.update([(0, 0, 0)], 0.5), ['y'])
        self.assertEqual(pad.update([(mask('x'), 0, 0)], 0.6), [])
        self.assertEqual(pad.update([(mask('x', 'y'), 0, 0)], 0.7), ['consoles'])  # the second press: the menu, once
        self.assertEqual(pad.update([(mask('x', 'y'), 0, 0)], 0.8), [])
        self.assertEqual(pad.update([(mask('y'), 0, 0)], 0.9), [])                # neither X nor Y acts alone afterwards
        self.assertEqual(pad.update([(0, 0, 0)], 1.0), [])
        self.assertEqual(pad.update([(mask('y'), 0, 0)], 1.1), [])                # a new gesture: Y alone is Y again
        self.assertEqual(pad.update([(0, 0, 0)], 1.2), ['y'])
        self.assertEqual(pad.update([(mask('x', 'y'), 0, 0)], 1.3), ['consoles'])  # both in the same poll
        self.assertEqual(pad.update([(0, 0, 0)], 1.4), [])
        self.assertEqual(pad.update([(mask('a', 'x'), 0, 0)], 1.5), ['a'])        # A does not wait for a release
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 1.6), ['x'])
        self.assertEqual(pad.update([(mask('start', 'lb', 'back'), 0, 0)], 1.7), ['lb', 'back', 'start'])
        # X let go as Y goes down in one poll: two singles, never a chord (the review's N1)
        pad.update([(0, 0, 0)], 1.75)
        pad.update([(mask('x'), 0, 0)], 1.76)
        self.assertEqual(pad.update([(mask('y'), 0, 0)], 1.77), ['x'])
        self.assertEqual(pad.update([(0, 0, 0)], 1.78), ['y'])
        # a press that disarms the pad (a window without focus) forgets a half gesture
        pad.update([(0, 0, 0)], 1.8)
        pad.update([(mask('x'), 0, 0)], 1.9)
        pad.update([(mask('x'), 0, 0)], 2.0, enabled=False)
        self.assertEqual(pad.update([(0, 0, 0)], 2.1), [])
        self.assertEqual(pad.update([(0, 0, 0)], 2.2), [])

    def test_triggers_are_the_bridge_bits_above_every_sdl_button(self):
        source = (Path(__file__).resolve().parents[1] / 'native/player_gamepad.c').read_text(encoding='utf-8')
        self.assertIn('RR_PAD_LEFT_TRIGGER (1u << %d)' % fe.BUTTONS['l2'], source)
        self.assertIn('RR_PAD_RIGHT_TRIGGER (1u << %d)' % fe.BUTTONS['r2'], source)
        self.assertGreater(fe.BUTTONS['l2'], 21)

    def test_directions_repeat_faster_when_held_and_disabling_disarms(self):
        pad = fe.GridPad()
        pad.update([(0, 0, 0)], 0.0)
        self.assertEqual(pad.update([(0, 0, 30000)], 0.0), [('move', 0, 1)])
        self.assertEqual(pad.update([(0, 0, 30000)], 0.2), [])
        self.assertEqual(pad.update([(0, 0, 30000)], 0.36), [('move', 0, 1)])
        self.assertEqual(pad.update([(mask('left'), 0, 0)], 0.4), [('move', -1, 0)])
        self.assertEqual(pad.update([(0, 30000, 20000)], 0.5), [('move', 1, 0)])   # the axis pushed further wins
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 0.6, enabled=False), [])
        self.assertEqual(pad.update([(mask('a'), 0, 0)], 0.7), [])                # not armed again until at rest


class MemoryFile(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.path = self.folder / 'front-end.json'

    def test_round_trip(self):
        memory = fe.Memory(self.path)
        memory.console, memory.order, memory.columns = 'md', 'title', {'md': 7, 'favorites': 5}
        memory.mark_played(game('Sonic', 'md'), now=1234.0)
        again = fe.Memory(self.path)
        self.assertEqual((again.console, again.order, again.columns), ('md', 'title', {'md': 7, 'favorites': 5}))
        self.assertEqual(again.played, {fe.game_key(game('Sonic', 'md')): 1234.0})

    def test_bad_entries_are_left_out(self):
        good = fe.game_key(game('Ok'))
        self.path.write_text(json.dumps({'schema': 1, 'console': '../x', 'order': 'random',
                                         'columns': {'sms': 3, 'md': 6, 'gb': 'many', 'BAD!': 5},
                                         'played': {good: 10, 'sms:nothex': 5, 'md:' + 'a' * 64: -1}}),
                             encoding='utf-8')
        memory = fe.Memory(self.path)
        self.assertEqual((memory.console, memory.order), ('', fe.ORDERS[0]))
        self.assertEqual(memory.columns, {'md': 6})
        self.assertEqual(memory.played, {good: 10.0})

    def test_other_schema_and_broken_file_start_empty(self):
        for text in ('{"schema": 2, "console": "md"}', '{broken', '[]'):
            self.path.write_text(text, encoding='utf-8')
            memory = fe.Memory(self.path)
            self.assertEqual((memory.console, memory.columns, memory.played), ('', {}, {}))

    def test_played_is_bounded(self):
        memory = fe.Memory(self.path)
        memory.played = {f'sms:{sha(str(i))}': float(i + 1) for i in range(fe.MAX_PLAYED)}
        memory.mark_played(game('Newest'), now=10.0 ** 9)
        self.assertEqual(len(memory.played), fe.MAX_PLAYED)
        self.assertNotIn(f'sms:{sha("0")}', memory.played)          # the oldest went


class SavedCovers(unittest.TestCase):
    def test_cached_cover_reads_only_what_is_saved_never_the_executable(self):
        from unittest.mock import patch
        from PIL import Image
        from retrorecomp.game_details import Cards
        folder = Path(tempfile.mkdtemp())
        cards = Cards(folder)
        bare, boxed = game('No cover'), game('Boxed')
        with patch('retrorecomp.game_details.pe_icon', side_effect=AssertionError('executable read')),              patch('retrorecomp.game_details.elf_icon', side_effect=AssertionError('executable read')),              patch('retrorecomp.game_details.boxart_cache_directory', return_value=folder / 'BoxArt'):
            self.assertIsNone(cards.cached_cover(bare))
            picture = folder / 'box.png'
            Image.new('RGB', (30, 40), 'red').save(picture)
            cards.set_cover(boxed, picture.read_bytes(), override=True)
            self.assertTrue(cards.cached_cover(boxed).startswith(b'\x89PNG'))


class Inventory:
    def __init__(self, games):
        self.games = games

    def snapshot(self):
        return list(self.games)

    def set_favorite(self, target, value):
        for entry in self.games:
            if (entry.system, entry.identity) == (target.system, target.identity):
                entry.favorite = value


class HiddenView(unittest.TestCase):
    """The view in a withdrawn window: never shown, no gamepad, covers from a stand-in."""

    def setUp(self):
        release_tk(self)                      # first: its cleanup runs after root.destroy (tests/tk_cleanup.py)
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        from retrorecomp import front_end_view
        self.games = ([game(f'Master {i:02d}', 'sms') for i in range(9)]
                      + [game('Super Mario Land', 'gb', favorite=True), game('Tetris', 'gb'),
                         game('Sonic', 'md', favorite=True)])
        self.owner = Mock(tr=lambda key, **values: key + (repr(sorted(values.items())) if values else ''),
                          ui_font='TkDefaultFont', language='en', busy=False, updating=False, compiled_view=None,
                          front_end_fullscreen=False, app=self.root, compiled_inventory=Inventory(self.games),
                          custom_settings_hint=lambda game: None, custom_settings_on=lambda game: False,
                          custom_settings_profile=lambda game: False, game_running=lambda game: False)
        cards = Mock()
        cards.cached_cover.return_value = None
        cards.metadata.return_value = {}
        self.folder = Path(tempfile.mkdtemp())
        original = front_end_view.FrontEndView.start_controller
        front_end_view.FrontEndView.start_controller = lambda view: None      # no gamepad bridge in the suite
        self.addCleanup(setattr, front_end_view.FrontEndView, 'start_controller', original)
        self.view = front_end_view.FrontEndView(self.owner, self.root, memory=fe.Memory(self.folder / 'fe.json'),
                                                cards=cards)
        self.addCleanup(self.view.loader.close)                      # its cover thread stops with the test
        self.view.pack(fill='both', expand=True)
        # A withdrawn window is never mapped, so it has no size of its own: give the wall the size of a window.
        self.view.wall.winfo_width = lambda: 1000
        self.view.wall.winfo_height = lambda: 600
        self.view.tabs.winfo_width = lambda: 1000
        self.view.show()
        self.root.update()

    def test_the_ring_counts_the_recompilations_turns_then_ticks_and_goes(self):
        # Arthur, 30 Nov 2026: in the front-end, a small turning ring with the number of recompilations running.
        canvas = self.view.tabs
        badge = lambda: canvas.find_withtag('tool_badge')
        texts = lambda: [canvas.itemcget(item, 'text') for item in badge() if canvas.type(item) == 'text']
        self.assertEqual(badge(), ())                         # nothing running: nothing drawn
        self.owner.queue_counts = Mock(return_value=(2, 0))
        self.view.badge_tick()
        self.assertEqual(texts(), ['2'])
        arc = canvas.find_withtag('badge_arc')[0]
        before = float(canvas.itemcget(arc, 'start'))
        self.view.badge_tick()
        self.assertNotEqual(float(canvas.itemcget(arc, 'start')), before)     # it turns
        self.owner.queue_counts = Mock(return_value=(0, 3))   # covers alone are not recompilations
        self.view.badge_tick()
        self.assertEqual(texts(), [])
        self.assertEqual(canvas.find_withtag('badge_arc'), ())
        self.assertTrue(badge())                              # the green tick, for a moment
        self.view.badge_done_until = 1.0                      # its 3 s are over
        self.view.badge_tick()
        self.assertEqual(badge(), ())

    def test_strip_has_the_favourites_then_the_consoles_and_opens_on_a_console(self):
        ids = [entry.id for entry, _ in self.view.shelves]
        self.assertEqual(ids[0], 'favorites')
        self.assertEqual(set(ids[1:]), {'sms', 'gb', 'md'})
        self.assertNotIn(self.view.shelf_id(), ('favorites', 'search'))

    def test_covers_per_row_are_remembered_per_console(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        start = self.view.layout.columns
        self.view.change_columns(1)
        self.assertEqual(self.view.memory.columns['sms'], start + 1)
        for _ in range(20):
            self.view.change_columns(-1)
        self.assertEqual(self.view.layout.columns, fe.MIN_COLUMNS)
        self.view.select_shelf(self.view.index_of('gb'), slide=False)
        self.assertNotIn('gb', self.view.memory.columns)
        self.assertEqual(json.loads((self.folder / 'fe.json').read_text(encoding='utf-8'))['columns'],
                         {'sms': fe.MIN_COLUMNS})

    def lb_rb(self, start, event):
        """Where LB / RB lead from entry `start`: the reference the wheel and Ctrl+arrows follow."""
        self.view.select_shelf(start, slide=False)
        self.view.pad_event(event)
        return self.view.shelf

    def wheel(self, delta=0, num=0):
        """A wheel event over the strip, as Tk gives it (a withdrawn window gets no generated events)."""
        return self.view.strip_wheel(SimpleNamespace(delta=delta, num=num))

    def test_the_strip_s_wheel_and_ctrl_arrows_are_bound(self):
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.assertIn('strip_wheel', self.view.tabs.bind(sequence), sequence)
        for widget in (self.view.wall, self.view.tabs, self.view.details):     # from anywhere in the front-end
            self.assertIn('previous_console', widget.bind('<Control-Left>'))
            self.assertIn('next_console', widget.bind('<Control-Right>'))
        # The covers keep their own wheel (scrolling) and Ctrl+wheel (covers per row); the plain arrows move between
        # covers; Ctrl+F still searches; none of them is one of the strip's.
        self.assertIn('wheel', self.view.wall.bind('<MouseWheel>'))
        self.assertNotIn('strip_wheel', self.view.wall.bind('<MouseWheel>'))
        self.assertIn('zoom_wheel', self.view.wall.bind('<Control-MouseWheel>'))
        for sequence in ('<Left>', '<Right>', '<Control-f>'):
            self.assertNotIn('console', self.view.wall.bind(sequence), sequence)
        self.assertEqual(self.view.tabs.bind('<Control-MouseWheel>'), '')

    def test_the_wheel_over_the_strip_changes_console_one_notch_for_one_like_lb_rb(self):
        count = len(self.view.shelves)
        for start in (0, count - 1):                                       # round at both ends, as LB / RB are
            for delta, event in ((-120, 'rb'), (120, 'lb')):               # down: the next; up: the previous
                expected = self.lb_rb(start, event)
                self.view.select_shelf(start, slide=False)
                self.assertEqual(self.wheel(delta), 'break')
                self.assertEqual(self.view.shelf, expected, (start, delta))
        self.view.select_shelf(0, slide=False)
        self.wheel(-240)                                                   # two notches in one event: two consoles
        self.assertEqual(self.view.shelf, 2 % count)
        for _ in range(3):                                                 # a fine wheel: a console per 120
            self.wheel(-40)
        self.assertEqual(self.view.shelf, 3 % count)
        self.wheel(num=5)                                                  # X11's wheel: down is the next
        self.assertEqual(self.view.shelf, 4 % count)
        self.wheel(num=4)
        self.assertEqual(self.view.shelf, 3 % count)

    def test_ctrl_left_and_right_change_console_like_lb_and_rb(self):
        count = len(self.view.shelves)
        for method, event in ((self.view.next_console, 'rb'), (self.view.previous_console, 'lb')):
            for start in (0, count - 1):
                expected = self.lb_rb(start, event)
                self.view.select_shelf(start, slide=False)
                self.assertEqual(method(SimpleNamespace()), 'break')
                self.assertEqual(self.view.shelf, expected, (event, start))

    def test_the_wheel_and_ctrl_arrows_leave_the_typed_search_and_the_menu_alone(self):
        self.view.open_search()
        for key in 'MA':
            self.view.type(key)
        self.view.next_console()
        self.wheel(-120)
        self.assertEqual(self.view.shelf_id(), 'search')
        self.assertTrue(self.view.editing)
        self.view.type('done')
        self.view.back()
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        self.view.open_menu()
        self.assertIsNotNone(self.view.menu_items)
        self.view.previous_console()
        self.wheel(120)
        self.assertEqual(self.view.shelf_id(), 'sms')

    def test_favourites_and_back_to_the_console(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        self.view.toggle_favorites()
        self.assertEqual(self.view.shelf_id(), 'favorites')
        self.assertEqual({g.title for g in self.view.games}, {'Super Mario Land', 'Sonic'})
        self.view.toggle_favorites()
        self.assertEqual(self.view.shelf_id(), 'sms')

    def test_search_typed_on_the_keyboard_then_closed_by_back(self):
        self.view.select_shelf(self.view.index_of('md'), slide=False)
        self.view.open_search()
        self.assertTrue(self.view.editing)
        for key in 'MARIO':
            self.view.type(key)
        self.assertEqual(self.view.shelf_id(), 'search')
        self.assertEqual([g.title for g in self.view.games], ['Super Mario Land'])
        self.view.type('done')
        self.assertFalse(self.view.editing)
        self.assertTrue(self.view.search_open)
        self.view.back()                                    # Back leaves the search first
        self.assertFalse(self.view.search_open)
        self.assertEqual(self.view.shelf_id(), 'md')
        self.view.open_search()
        self.view.type('done')                               # an empty search closes at once
        self.assertFalse(self.view.search_open)

    def test_back_asks_before_leaving_and_no_keeps_the_front_end(self):
        self.view.back()
        self.assertEqual(self.view.menu_heading, 'front_end_leave_question')
        self.assertEqual([key for key, _, _ in self.view.menu_items], ['front_end_yes', 'front_end_no'])
        self.view.step(1, 0)
        self.view.accept()                                  # No
        self.owner.toggle_front_end.assert_not_called()
        self.view.back()
        self.view.accept()                                  # Yes is chosen first
        self.owner.toggle_front_end.assert_called_once()

    def settle_menu(self):
        """The menu's slide to its end, frame after frame (a withdrawn window runs no timers by itself)."""
        while self.view.menu_glide.offset:
            self.view.menu_glide.step()

    def test_the_actions_menu_turns_with_the_choice_in_the_middle(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        for height in (900, 300, 120):          # a tall wall, a short one (720p, a small window), a tiny one
            self.view.wall.winfo_height = lambda height=height: height
            self.view.open_menu()
            box = self.view.menu_geometry()
            count = len(self.view.menu_items)
            self.assertEqual(box.visible % 2, 1)
            self.assertEqual(box.half, box.visible // 2)
            if height >= 300:                   # inside the wall (a tiny one keeps one row and overflows)
                self.assertLessEqual(box.top + box.height, self.view.wall.canvasy(0) + height)
            enabled = [index for index, (_, _, on) in enumerate(self.view.menu_items) if on]
            # The stick to the last row: every enabled row comes to the middle slot once.
            seen = []
            for _ in range(len(enabled) - 1):
                self.view.pad_event(('move', 0, 1))
                self.assertTrue(self.view.menu_glide.offset)        # it slides...
                self.settle_menu()                                   # ...and lands
                box = self.view.menu_geometry()
                self.assertEqual(box.first + box.half, self.view.menu_index)
                seen.append(self.view.menu_index)
            self.assertEqual(seen, enabled[1:], height)
            self.assertEqual(self.view.menu_items[self.view.menu_index][0], 'front_end_quit')
            box = self.view.menu_geometry()
            self.assertEqual(box.hidden[1], 0)                     # the padded end: nothing below the last row
            self.view.close_menu()
        self.view.wall.winfo_height = lambda: 300
        self.view.open_menu()
        enabled = [index for index, (_, _, on) in enumerate(self.view.menu_items) if on]
        # Up from the first row goes round to the last; Home, End, LB / RB a page; the wheel a notch a row.
        self.view.step(0, -1)
        self.assertEqual(self.view.menu_index, enabled[-1])
        self.assertLessEqual(abs(self.view.menu_glide.offset),
                             (self.view.menu_visible // 2 + 1) * self.view.menu_line)   # a long jump stays short
        self.view.end(-1)
        self.assertEqual(self.view.menu_index, enabled[0])
        self.view.pad_event('rb')
        self.assertGreater(self.view.menu_index, 1)
        self.view.pad_event('lb')
        self.assertEqual(self.view.menu_index, enabled[0])
        self.view.end(1)
        self.assertEqual(self.view.menu_index, enabled[-1])
        self.view.wheel(SimpleNamespace(delta=120, num=0))
        self.assertEqual(self.view.menu_index, enabled[-2])
        self.view.wheel(SimpleNamespace(delta=-240, num=0))
        self.assertEqual(self.view.menu_index, enabled[0])          # two notches down from Leave: round to the top
        self.assertEqual(self.view.shelf_id(), 'sms')               # none of it moved the console
        self.settle_menu()
        # A click on another row chooses it (the wheel turns to it); on the chosen row it runs.
        box = self.view.menu_geometry()
        below = next(index for index in range(self.view.menu_index + 1, len(self.view.menu_items))
                     if self.view.menu_items[index][2])
        y = box.rows_top + (below - box.first) * box.line + box.line // 2 - self.view.wall.canvasy(0)
        self.assertEqual(self.view.menu_hit(box.left + 20, y), below)
        self.view.clicked(SimpleNamespace(x=box.left + 20, y=y, state=0))
        self.assertEqual(self.view.menu_index, below)
        self.assertIsNotNone(self.view.menu_items)
        middle = box.rows_top + box.half * box.line + box.line // 2 - self.view.wall.canvasy(0)
        self.assertEqual(self.view.menu_hit(box.left + 20, middle + round(self.view.menu_glide.offset)), below)
        self.settle_menu()
        self.view.clicked(SimpleNamespace(x=box.left + 20, y=middle, state=0))
        self.owner.choose_compiled_covers.assert_called_once()     # row 1, « Choose a cover », ran
        # A click in the panel off the rows keeps the menu; outside it, it closes.
        self.view.open_menu()
        box = self.view.menu_geometry()
        self.view.clicked(SimpleNamespace(x=box.left + 4, y=box.top + 4 - self.view.wall.canvasy(0), state=0))
        self.assertIsNotNone(self.view.menu_items)
        self.view.clicked(SimpleNamespace(x=box.left - 20, y=box.top + 4 - self.view.wall.canvasy(0), state=0))
        self.assertIsNone(self.view.menu_items)

    def test_the_whole_list_style_fits_the_wall_then_scrolls(self):
        """Options › « Whole list »: the actions menu as a plain list; the wheel is the default."""
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        self.view.open_menu()
        self.assertIsNotNone(self.view.menu_geometry().half)             # the default: the wheel
        self.view.close_menu()
        self.owner.front_end_menu = SimpleNamespace(get=lambda: 'list')
        self.view.wall.winfo_height = lambda: 900
        self.view.open_menu()
        box = self.view.menu_geometry()
        count = len(self.view.menu_items)
        self.assertIsNone(box.half)
        self.assertEqual(box.visible, count)                             # every row, inside the wall
        self.assertLessEqual(box.top + box.height, self.view.wall.canvasy(0) + 900)
        self.view.close_menu()
        self.view.wall.winfo_height = lambda: 300
        self.view.open_menu()
        box = self.view.menu_geometry()
        self.assertLess(box.visible, count)                              # too short: it scrolls
        self.assertLessEqual(box.top + box.height, self.view.wall.canvasy(0) + 300)
        self.assertGreaterEqual(box.font.metrics('linespace'), self.view.font_menu_small.metrics('linespace'))
        enabled = [index for index, (_, _, on) in enumerate(self.view.menu_items) if on]
        seen = []
        for _ in range(len(enabled) - 1):
            self.view.pad_event(('move', 0, 1))
            self.assertEqual(self.view.menu_glide.offset, 0)              # a list does not slide
            box = self.view.menu_geometry()
            self.assertTrue(box.first <= self.view.menu_index < box.first + box.visible)
            seen.append(self.view.menu_index)
        self.assertEqual(seen, enabled[1:])
        self.assertEqual(box.hidden[1], 0)
        self.assertGreater(box.hidden[0], 0)
        # A click on the mark above pages up; a click on a row runs it at once.
        above = box.rows_top - self.view.px(8) - self.view.wall.canvasy(0)
        self.assertEqual(self.view.menu_mark(box.left + 20, above), -1)
        self.view.end(-1)
        box = self.view.menu_geometry()
        y = box.rows_top + box.line + box.line // 2 - self.view.wall.canvasy(0)
        self.view.clicked(SimpleNamespace(x=box.left + 20, y=y, state=0))
        self.owner.choose_compiled_covers.assert_called_once()           # row 1 ran on the first click

    def test_a_question_stays_a_plain_list_and_a_click_answers_at_once(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        self.view.confirm_leave()
        box = self.view.menu_geometry()
        self.assertIsNone(box.half)
        self.assertEqual(box.visible, 2)
        self.view.step(0, 1)
        self.assertEqual(self.view.menu_glide.offset, 0)            # a list does not slide
        y = box.rows_top + box.line // 2 - self.view.wall.canvasy(0)
        self.view.clicked(SimpleNamespace(x=box.left + 20, y=y, state=0))
        self.owner.toggle_front_end.assert_called_once()           # Yes, at once

    def test_quit_sits_below_leave_in_every_menu_and_asks_on_the_pad(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        single = [key for key, _, _ in self.view.actions()]
        self.assertEqual(single[single.index('front_end_leave') + 1], 'front_end_quit')
        self.assertEqual(single[-1], 'front_end_quit')
        self.view.selected.update({0, 1})
        several = [key for key, _, _ in self.view.actions()]
        self.assertEqual(several[several.index('front_end_leave') + 1], 'front_end_quit')
        self.view.selected.clear()
        self.view.open_menu()
        index = [key for key, _, _ in self.view.menu_items].index('front_end_quit')
        self.view.menu_index = index
        self.view.pad_event('a')                                # A confirms like the other entries
        self.assertEqual(self.view.menu_heading, 'front_end_quit_question')
        self.assertEqual([key for key, _, _ in self.view.menu_items], ['front_end_yes', 'front_end_no'])
        self.assertEqual(self.view.menu_index, 1)               # No by default
        self.view.pad_event('a')
        self.owner.close.assert_not_called()
        self.assertIsNone(self.view.menu_items)
        self.view.confirm_quit()
        self.view.pad_event(('move', -1, 0))
        self.view.pad_event('a')                                # Yes: the window's normal close handler
        self.owner.close.assert_called_once_with()
        self.owner.toggle_front_end.assert_not_called()

    def play_pad(self, *frames):
        """A fake gamepad: the buttons held at each poll, run through the wall's own GridPad into the view's pad_event."""
        self.view.pad.armed, self.view.pad.buttons = True, 0
        for held in frames:
            for event in self.view.pad.update([(mask(*held), 0, 0)], time.monotonic()):
                self.view.pad_event(event)

    def test_x_and_y_together_open_the_consoles_menu_and_each_alone_still_acts_on_the_release(self):
        # Arthur, 6 December 2026 (Q9). X alone is full screen, Y alone the actions menu: both when let go; together, the consoles menu.
        self.view.toggle_tv = Mock()
        self.play_pad(('x',))
        self.view.toggle_tv.assert_not_called()                  # a press alone does nothing yet
        self.play_pad(('x',), ())
        self.view.toggle_tv.assert_called_once_with()           # the release does
        self.assertIsNone(self.view.menu_items)
        self.play_pad(('y',))
        self.assertIsNone(self.view.menu_items)
        self.play_pad(('y',), ())
        self.assertEqual(self.view.menu_heading, None)
        self.assertIsNotNone(self.view.menu_items)              # the actions menu of the focused game
        self.assertNotIn('shelf:0', [key for key, _, _ in self.view.menu_items])
        self.view.close_menu()
        self.view.toggle_tv.reset_mock()
        before = self.view.shelf
        self.play_pad(('x',), ('x', 'y'), ('y',), ())
        self.view.toggle_tv.assert_not_called()                  # the chord cancelled both singles
        self.assertEqual(self.view.menu_heading, self.view.tr('front_end_consoles'))
        keys = [key for key, _, _ in self.view.menu_items]
        self.assertEqual(keys, [f'shelf:{index}' for index in range(len(self.view.shelves))])
        self.assertEqual(self.view.menu_index, before)           # the chosen entry is on its row
        self.assertEqual(self.view.menu_label(keys[before]).split('  (')[0], self.view.shelves[before][0].name)
        self.view.menu_index = len(keys) - 1
        self.view.pad_event('a')                                 # A goes to that console
        self.assertIsNone(self.view.menu_items)
        self.assertEqual(self.view.shelf, len(keys) - 1)
        self.play_pad(('x', 'y'), ())
        self.assertIsNotNone(self.view.menu_items)
        self.play_pad(('x', 'y'), ())                            # the same chord closes it
        self.assertIsNone(self.view.menu_items)
        self.play_pad(('x', 'y'), ())
        self.view.pad_event('b')                                 # B closes it too, without moving
        self.assertIsNone(self.view.menu_items)
        self.assertEqual(self.view.shelf, len(keys) - 1)
        self.view.toggle_tv.assert_not_called()
        # a question on the wall (the review's N4): the chord does not answer it, nor replace it
        self.view.confirm_leave()
        self.play_pad(('x', 'y'), ())
        self.assertEqual(self.view.menu_heading, self.view.tr('front_end_leave_question'))
        self.view.close_menu()

    def test_quit_while_converting_reaches_the_close_path_stop_question(self):
        from retrorecomp.gui import Application
        app = Mock(updating=False, busy=True, closing_after_recompile=False, close_when_idle=False)
        app.cancel.is_set.return_value = False
        app.stop.return_value = True                              # the « stop now / wait » question, answered
        self.owner.close = lambda: Application.close(app)
        self.view.confirm_quit()
        self.view.pad_event(('move', -1, 0))
        self.view.pad_event('a')
        app.stop.assert_called_once_with()
        self.assertTrue(app.close_when_idle)
        app.app.destroy.assert_not_called()                       # it closes once the conversions stopped

    def test_the_pad_drives_a_dialog_of_the_closing_path(self):
        import tkinter as tk
        from tkinter import ttk
        window = tk.Toplevel(self.root)
        self.addCleanup(window.destroy)
        pressed = []
        first = ttk.Button(window, text='one', command=lambda: pressed.append('one'))
        second = ttk.Button(window, text='two', command=lambda: pressed.append('two'))
        first.pack()
        second.pack()
        window.update_idletasks()
        first.focus_set()
        self.view.dialog_pad_event(('move', 1, 0), first)
        second.focus_force()
        self.view.dialog_pad_event('a', second)
        self.assertEqual(pressed, ['two'])
        closed = []
        window.bind('<Escape>', lambda event: closed.append(True))
        window.update()
        self.view.dialog_pad_event('b', second)
        window.update()
        self.assertTrue(closed)

    def test_control_and_shift_clicks_choose_several_games_and_the_menu_acts_on_all(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        layout = self.view.layout

        def click(index, state=0):
            x, y = layout.origin(index)
            event = Mock(x=x + 10, y=y + 10 - self.view.wall.canvasy(0), state=state)
            self.view.clicked(event)

        click(0)
        click(2, 0x4)
        click(4, 0x1)
        self.assertEqual(len(self.view.selected), 4)                        # 0, then 2 to 4
        keys = [key for key, _, _ in self.view.actions()]
        self.assertIn('front_end_find_covers', keys)
        self.assertIn('front_end_choose_covers', keys)
        dict((key, action) for key, action, _ in self.view.actions())['front_end_choose_covers']()
        chosen = self.owner.choose_compiled_covers.call_args[0][0]
        self.assertEqual(len(chosen), 4)
        self.view.back()                                                    # Back clears the selection first
        self.assertEqual(self.view.selected, set())
        self.assertIsNone(self.view.menu_items)

    def test_games_without_a_saved_cover_are_offered_an_online_search_for_the_front_end(self):
        self.view.select_shelf(self.view.index_of('gb'), slide=False)
        deadline = time.monotonic() + 5                      # the loader finds no saved cover for either game
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
            if all(fe.game_key(g) in self.view.no_cover for g in self.view.games):
                break
        items = {key: (action, enabled) for key, action, enabled in self.view.actions()}
        self.assertTrue(items['front_end_find_missing'][1])
        self.assertEqual(self.view.menu_label('front_end_find_missing'), "front_end_find_missing[('count', 2)]")
        self.view.cards.online_cover.return_value = None
        items['front_end_find_missing'][0]()
        self.assertEqual(self.view.searching, (0, 2, 0))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
            if self.view.searching is None:
                break
        self.assertEqual(self.view.cards.online_cover.call_count, 2)
        self.assertEqual(self.view.search_result, (2, 2, 0))

    def test_cover_searches_asked_in_a_row_queue_one_worker_no_duplicate_none_lost(self):
        import threading
        self.view.select_shelf(self.view.index_of('gb'), slide=False)
        games = list(self.view.games)
        first, second = games[:1], games[1:2]
        gate, order = threading.Event(), []
        def online_cover(game):
            order.append(fe.game_key(game))
            gate.wait(5)
            return None
        self.view.cards.online_cover.side_effect = online_cover
        self.view.find_covers(first, 'gb')
        self.view.find_covers(second, 'other')
        self.view.find_covers(second, 'other')       # already waiting: ignored
        self.view.find_covers(first, 'gb')           # already running: ignored
        self.assertEqual([name for name, _ in self.view.search_queue], ['other'])
        self.assertEqual(self.view.searching[:2], (0, 1))
        gate.set()
        self.wait(lambda: self.view.searching is None and not self.view.search_queue and len(order) == 2)
        self.assertEqual(order, [fe.game_key(first[0]), fe.game_key(second[0])])
        self.assertIsNone(self.view.search_identity)
        self.view.find_covers(first, 'gb')           # finished: it may be asked again
        self.wait(lambda: self.view.searching is None and len(order) == 3)
        self.assertEqual(len(order), 3)
        self.view.find_covers(first, 'gb')
        self.view.find_covers(second, 'other')
        self.view.destroy()                          # closing drops the queue and never waits for it
        self.assertFalse(self.view.search_queue)
        self.assertTrue(self.view.search_stop.is_set())

    def test_the_pad_footer_ends_with_x_and_y_together_for_the_consoles(self):
        # Arthur, 7 December 2026: « X+Y  Consoles », after the other pad hints; not shown for the keyboard
        def texts():
            canvas = self.view.details
            return [(canvas.coords(item)[0], canvas.itemcget(item, 'text')) for item in canvas.find_all()
                    if canvas.type(item) == 'text']
        self.view.details.winfo_width = lambda: 1400
        self.view.force_pad_hints = True
        self.view.draw_details()
        shown = dict((text, x) for x, text in texts())
        self.assertIn('front_end_consoles', shown)
        self.assertIn('+', shown)
        self.assertGreater(shown['front_end_consoles'], shown['front_end_search'])      # after the others, rightmost
        self.assertLess(shown['+'], shown['front_end_consoles'])
        # apart from the others (Arthur, 7 December 2026): a divider and a wider gap before it
        gap = self.view.details.find_withtag('chord_gap')
        self.assertEqual(len(gap), 1)
        divider = self.view.details.coords(gap[0])[0]
        search_end = shown['front_end_search'] + self.view.font_hint.measure('front_end_search')
        self.assertGreater(divider, search_end)
        self.assertLess(divider, shown['+'])
        self.view.force_pad_hints = False
        self.view.draw_details()
        self.assertNotIn('front_end_consoles', [text for _, text in texts()])

    def test_u14_the_menu_has_no_columns_items_and_hosts_a_room_instead_of_a_later_network_play(self):
        # Arthur, 6 December 2026: more / fewer covers are on the pad and the strip's tools; network play exists now
        from retrorecomp.netplay.lobby_check import session_capable
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        game = self.view.games[0]
        items = {key: (action, enabled) for key, action, enabled in self.view.actions()}
        for gone in ('front_end_more_covers', 'front_end_fewer_covers', 'front_end_network_later'):
            self.assertNotIn(gone, items)
        action, enabled = items['mp_host_game']
        self.assertEqual(enabled, session_capable(game.system))
        action()
        self.owner.show_multiplayer.assert_called_once_with(pick=game)
        self.assertEqual(self.view.tr('front_end_more_covers'), 'front_end_more_covers')     # the tools keep their hints

    def test_u7_a_click_on_the_chosen_console_opens_the_consoles_menu_another_chooses_it(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        self.view.draw_tabs()
        boxes = {index: (left, right) for left, right, index in self.view.tab_boxes}
        chosen = self.view.shelf
        left, right = boxes[chosen]
        self.view.tab_clicked(Mock(x=(left + right) // 2))
        self.assertEqual(self.view.menu_heading, self.view.tr('front_end_consoles'))
        self.assertEqual(self.view.shelf, chosen)
        self.view.close_menu()
        other = next(index for index in boxes if index != chosen)
        left, right = boxes[other]
        self.view.tab_clicked(Mock(x=(left + right) // 2))
        self.assertIsNone(self.view.menu_items)
        self.assertEqual(self.view.shelf, other)

    def test_open_folder_leaves_full_screen_first_and_is_only_in_the_single_game_menu(self):
        from unittest.mock import patch
        game = self.view.games[0]
        self.assertIn('open_folder', [key for key, _, _ in self.view.actions()])
        self.view.owner.front_end_fullscreen = True
        self.view.owner.set_front_end_fullscreen = unittest.mock.Mock()
        with patch('retrorecomp.front_end_actions.open_local') as opened:
            self.view.open_folder(game)
        self.view.owner.set_front_end_fullscreen.assert_called_once_with(False)
        opened.assert_called_once()

    def test_custom_settings_is_a_tick_after_open_folder_with_a_reset_once_there_is_a_profile(self):
        keys = lambda: [key for key, _, _ in self.view.actions()]
        self.assertEqual(keys()[keys().index('open_folder') + 1], 'custom_settings')
        self.assertNotIn('custom_settings_reset', keys())
        self.view.owner.custom_settings_profile = lambda game: True
        self.assertEqual(keys()[keys().index('custom_settings') + 1], 'custom_settings_reset')
        self.assertLess(keys().index('custom_settings_reset'), keys().index('reconvert'))
        # Several games chosen: no custom settings (one game's profile each).
        self.view.selected = {fe.game_key(g) for g in self.view.games[:2]}
        self.assertNotIn('custom_settings', keys())
        self.view.selected = set()

    def test_the_tick_shows_in_the_label_and_a_greyed_line_says_why(self):
        self.view.owner.custom_settings_on = lambda game: False
        self.assertEqual(self.view.menu_label('custom_settings'), '[ ] custom_settings')
        self.view.owner.custom_settings_on = lambda game: True
        self.assertEqual(self.view.menu_label('custom_settings'), '[x] custom_settings')
        enabled = lambda: {key: on for key, _, on in self.view.actions()}['custom_settings']
        self.assertTrue(enabled())
        self.assertIsNone(self.view.menu_note('custom_settings'))
        self.view.owner.custom_settings_hint = lambda game: 'custom_settings_old_hint'
        self.assertFalse(enabled())
        self.assertEqual(self.view.menu_note('custom_settings'), 'custom_settings_old_hint')
        self.assertEqual(self.view.menu_note('front_end_find_cover'), 'front_end_only_note')
        self.view.open_menu()                                  # the menu draws with the note, no error
        self.view.close_menu()

    def test_the_tick_is_chosen_with_the_pad_like_any_line_and_the_reset_asks_first(self):
        game = self.view.focused()
        self.view.owner.custom_settings_profile = lambda game: True
        self.view.open_menu()
        keys = [key for key, _, _ in self.view.menu_items]
        self.view.menu_index = keys.index('custom_settings')
        self.view.accept()                                     # A / Enter on the line
        self.view.owner.toggle_custom_settings.assert_called_once_with(game)
        self.assertIsNone(self.view.menu_items)
        self.view.open_menu()
        self.view.menu_index = [key for key, _, _ in self.view.menu_items].index('custom_settings_reset')
        self.view.accept()                                     # the question, No first
        self.assertEqual(self.view.menu_heading, 'custom_settings_reset_question')
        self.assertEqual([key for key, _, _ in self.view.menu_items], ['front_end_yes', 'front_end_no'])
        self.assertEqual(self.view.menu_index, 1)
        self.view.owner.reset_custom_settings.assert_not_called()
        self.view.accept()                                     # No: nothing changed
        self.view.owner.reset_custom_settings.assert_not_called()
        self.view.open_menu()
        self.view.menu_index = [key for key, _, _ in self.view.menu_items].index('custom_settings_reset')
        self.view.accept()
        self.view.menu_index = 0
        self.view.accept()                                     # Yes
        self.view.owner.reset_custom_settings.assert_called_once_with(game)

    def test_the_reset_is_not_asked_while_the_game_runs(self):
        game = self.view.focused()
        self.view.owner.game_running = lambda game: True
        self.view.confirm_reset(game)
        self.view.owner.reset_custom_settings.assert_called_once_with(game)      # the owner says why it refuses
        self.assertIsNone(self.view.menu_items)

    def wait(self, condition, seconds=5):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not condition():
            self.root.update()
            time.sleep(0.01)

    def test_a_sharper_thumbnail_is_drawn_never_the_picture_of_the_old_one(self):
        """The blurred covers (20 Nov 2026): a thumbnail read again for a larger box must not be shown through the
        picture made, at the same size, from the smaller one."""
        from PIL import Image
        self.view.select_shelf(self.view.index_of('gb'), slide=False)
        self.root.update()
        target = self.view.games[0]
        key = fe.game_key(target)
        small = Image.new('RGB', (12, 16), 'red')
        self.view.events.put(('cover', self.view.loader.generation, key, small, 0.75))
        self.wait(lambda: key in self.view.thumbnails)
        self.view.draw_wall()
        old = {name: self.view.photos[name] for name in self.view.photos if name[0] == key}
        self.assertTrue(old)                                   # the small one, stretched to the tile
        sharp = Image.new('RGB', (300, 400), 'blue')
        self.view.events.put(('cover', self.view.loader.generation, key, sharp, 0.75))
        self.wait(lambda: self.view.thumbnails.get(key) is sharp)
        drawn = {self.view.wall.itemcget(item, 'image') for item in self.view.wall.find_withtag('tile')
                 if self.view.wall.type(item) == 'image'}
        self.assertTrue(drawn)
        self.assertFalse(drawn & {str(photo) for photo in old.values()})      # the old pictures are not reused

    def test_refresh_reads_the_cover_again_and_searches_it_online_only_when_missing_and_allowed(self):
        self.view.select_shelf(self.view.index_of('gb'), slide=False)
        self.wait(lambda: all(fe.game_key(g) in self.view.no_cover for g in self.view.games))
        target = self.view.games[0]
        items = {key: (action, enabled) for key, action, enabled in self.view.actions()}
        self.assertIn('front_end_refresh_cover', items)
        calls = self.view.cards.cached_cover.call_count
        self.owner.online.get.return_value = False                # online covers off: read again, nothing searched
        items['front_end_refresh_cover'][0]()
        self.wait(lambda: self.view.cards.cached_cover.call_count == calls + 1 and not self.view.refreshing)
        self.assertEqual(self.view.cards.cached_cover.call_count, calls + 1)
        self.view.cards.online_cover.assert_not_called()
        self.owner.online.get.return_value = True                 # on: still missing, so searched online
        self.view.cards.online_cover.return_value = None
        self.view.refresh_covers([target])
        self.wait(lambda: self.view.cards.online_cover.call_count == 1 and self.view.searching is None)
        self.view.cards.online_cover.assert_called_once_with(target)

    def test_the_round_scan_button_runs_the_compiled_games_scan_and_reads_every_cover_again(self):
        compiled = Mock(running=False)
        self.owner.ensure_compiled_view.return_value = compiled
        self.owner.compiled_view = compiled
        self.view.draw_tabs()
        box = next((x0, x1) for x0, x1, name in self.view.tool_boxes if name == 'scan')
        self.view.tab_clicked(Mock(x=(box[0] + box[1]) // 2))
        compiled.scan.assert_called_once_with()
        self.view.no_cover.add('x')
        calls = self.view.cards.cached_cover.call_count
        self.view.library_refreshed()
        self.assertNotIn('x', self.view.no_cover)
        self.wait(lambda: self.view.cards.cached_cover.call_count > calls)
        self.assertGreater(self.view.cards.cached_cover.call_count, calls)

    def test_the_cover_actions_open_the_box_art_window_of_gui_covers(self):
        self.view.select_shelf(self.view.index_of('sms'), slide=False)
        actions = {key: action for key, action, _ in self.view.actions()}
        actions['card_choose_cover']()
        self.owner.choose_compiled_covers.assert_called_once_with([self.view.focused()])

    def test_the_gamepad_does_nothing_while_a_game_runs(self):
        running = Mock()
        running.poll.return_value = None
        self.owner.compiled_view = Mock(game_process=running)
        pad = Mock()
        pad.poll.return_value = [(mask('r2'), 0, 0)] + [(0, 0, 0)] * 3
        self.view.controller = pad
        self.view.pad = fe.GridPad()
        self.view.pad.armed, self.view.pad.buttons = True, 0
        columns = self.view.layout.columns
        self.view.poll_controller()
        self.assertEqual(self.view.layout.columns, columns)
        self.view.controller = None


class FakeView:
    """Stands for FrontEndView in the mixin's tests: a frame that records what the window asks of it."""
    def __init__(self, owner, parent):
        import tkinter as tk
        self.frame = tk.Frame(parent)
        self.calls = []

    def __getattr__(self, name):
        if name in ('grid', 'grid_remove', 'winfo_manager'):
            return getattr(self.frame, name)
        return lambda *args, **kwargs: self.calls.append(name)


class Window(unittest.TestCase):
    """gui_front_end.FrontEndMixin on a stand-in window: entering and leaving, full screen, the start options."""

    def setUp(self):
        release_tk(self)                      # first: its cleanup runs after root.destroy
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        from retrorecomp.gui_front_end import FrontEndMixin

        class Owner(FrontEndMixin):
            pass

        owner = self.owner = Owner()
        root = owner.app = self.root
        owner.tr = lambda key, **values: key
        owner.hint = Mock()
        owner.decorate_button = Mock()
        owner.queue_background = Mock()
        owner.toggle_compiled_games = Mock()
        owner.close_options = Mock()
        owner.options_panel = None
        owner.collection_visible = False
        owner.front_end_visible = owner.front_end_fullscreen = False
        owner.front_end_view = None
        owner.header = tk.Frame(root, height=10)
        owner.header.pack(fill='x')
        owner.header_stripe = tk.Frame(root, height=2)
        owner.header_stripe.pack(fill='x')
        owner.body = tk.Frame(root)
        owner.body.pack(fill='both', expand=True)
        owner.toolbar = tk.Frame(owner.body)
        owner.toolbar.grid(row=0, column=0)
        owner.compiled_button = ttk.Button(owner.toolbar)
        owner.compiled_button.pack(side='left')
        owner.queue_actions = tk.Frame(owner.toolbar)
        owner.queue_actions.pack(side='left')
        # gui_panel.queue_actions_show: the queue's buttons (and its video timing, not in this stub) shown or hidden at once
        owner.queue_actions_show = lambda shown: (owner.queue_actions.pack(side='left', padx=(12, 0), after=owner.compiled_button)
                                                  if shown else owner.queue_actions.pack_forget())
        owner.body_rows_queue = Mock()      # gui_panel.body_rows_queue: the body's rows as gui.py lays them (window-tips, 7 Dec 2026)
        owner.credits_button = ttk.Button(owner.toolbar)
        owner.credits_button.pack(side='right')
        owner.count_label = ttk.Label(owner.toolbar)
        owner.count_label.pack(side='right')
        owner.report_button = ttk.Button(owner.toolbar)
        owner.report_button.pack(side='right')
        owner.knowledge_button = ttk.Button(owner.toolbar)
        owner.knowledge_button.pack(side='right')
        owner.discord_button = ttk.Button(owner.toolbar)        # left of Knowledge, as in gui.py
        owner.discord_button.pack(side='right')
        owner.place_count_label = lambda: owner.count_label.pack(side='right', before=owner.report_button)
        # The pair of buttons stands in its own frame, in the middle of the bar.
        owner.toolbar_centre = tk.Frame(owner.toolbar)
        owner.toolbar_centre.pack(side='left', expand=True)
        owner.front_end_button_create(owner.toolbar_centre, owner.toolbar).pack(side='right')
        owner.compiler_widgets = [tk.Frame(owner.body) for _ in range(2)]
        for row, widget in enumerate(owner.compiler_widgets, 1):
            widget.grid(row=row, column=0)
        footer = tk.Frame(owner.body)
        footer.grid(row=8, column=0)
        owner.status_dot = tk.Canvas(footer)
        self.fullscreen = []
        original = root.attributes

        def attributes(*args):
            if args and args[0] == '-fullscreen':
                self.fullscreen.append(args)          # never a real full screen in the suite
                return None
            return original(*args)

        root.attributes = attributes
        patcher = patch('retrorecomp.front_end_view.FrontEndView', FakeView)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_button_opens_in_the_window_and_full_screen_has_its_own_button(self):
        owner = self.owner
        self.assertEqual(owner.front_end_screen_button.winfo_manager(), '')     # hidden outside the front-end
        owner.front_end_button.invoke()
        # Arthur, 17 Nov 2026: the Front-end button stays in the window; Full screen appears left of it.
        self.assertTrue(owner.front_end_visible)
        self.assertFalse(owner.front_end_fullscreen)
        self.assertEqual(self.fullscreen, [])
        self.assertEqual(owner.front_end_screen_button.winfo_manager(), 'pack')
        # Left of Discord in the toolbar (packed right after it, Arthur 28 Nov), no longer beside the Front-end button.
        order = owner.toolbar.pack_slaves()
        self.assertEqual(order.index(owner.front_end_screen_button), order.index(owner.discord_button) + 1)
        self.assertNotIn(owner.front_end_screen_button, owner.toolbar_centre.pack_slaves())
        self.assertEqual(owner.front_end_button.master, owner.toolbar_centre)
        # Arrows out to the corners; arrows in once the front-end fills the screen.
        self.assertEqual(owner.decorate_button.call_args_list[-1].args[1:], ('fullscreen_enter',))
        self.assertEqual((owner.header.winfo_manager(), owner.toolbar.winfo_manager()), ('pack', 'grid'))
        owner.front_end_screen_button.invoke()
        self.assertTrue(owner.front_end_visible and owner.front_end_fullscreen)
        self.assertEqual(self.fullscreen[-1], ('-fullscreen', True))
        self.assertEqual(owner.decorate_button.call_args_list[-1].args[1:], ('fullscreen_exit',))
        self.assertEqual(owner.front_end_screen_button.cget('text'), 'front_end_window')
        self.assertEqual(owner.header.winfo_manager(), '')
        self.assertEqual(owner.toolbar.winfo_manager(), '')
        self.assertEqual(owner.status_dot.master.winfo_manager(), '')
        self.assertTrue(all(w.winfo_manager() == '' for w in owner.compiler_widgets))
        self.assertIn('show', owner.front_end_view.calls)
        # X / F11: back to the window, still in the front-end.
        owner.set_front_end_fullscreen(False)
        self.assertEqual(owner.decorate_button.call_args_list[-1].args[1:], ('fullscreen_enter',))
        self.assertEqual(self.fullscreen[-1], ('-fullscreen', False))
        self.assertTrue(owner.front_end_visible)
        self.assertEqual((owner.header.winfo_manager(), owner.toolbar.winfo_manager()), ('pack', 'grid'))
        owner.set_front_end_fullscreen(True)
        # Leaving (from full screen): the window and the queue come back.
        owner.toggle_front_end()
        self.assertFalse(owner.front_end_visible or owner.front_end_fullscreen)
        self.assertEqual(self.fullscreen[-1], ('-fullscreen', False))
        self.assertEqual((owner.header.winfo_manager(), owner.toolbar.winfo_manager()), ('pack', 'grid'))
        self.assertTrue(all(w.winfo_manager() == 'grid' for w in owner.compiler_widgets))
        self.assertEqual(owner.queue_actions.winfo_manager(), 'pack')
        self.assertEqual(owner.front_end_screen_button.winfo_manager(), '')
        self.assertIn('close_controller', owner.front_end_view.calls)
        owner.toggle_compiled_games.assert_not_called()

    def test_opened_from_compiled_games_it_goes_back_there_and_can_open_in_a_window(self):
        owner = self.owner
        owner.collection_visible = True
        owner.toggle_compiled_games.side_effect = lambda: setattr(owner, 'collection_visible',
                                                                  not owner.collection_visible)
        owner.enter_front_end(fullscreen=False)
        self.assertFalse(owner.front_end_fullscreen)
        self.assertEqual(self.fullscreen, [])
        self.assertEqual(owner.header.winfo_manager(), 'pack')
        owner.leave_front_end()
        self.assertTrue(owner.collection_visible)
        self.assertEqual(owner.toggle_compiled_games.call_count, 2)

    def test_the_second_start_option_is_greyed_until_the_first_is_ticked(self):
        import tkinter as tk
        from tkinter import ttk
        owner = self.owner
        owner.start_front_end = tk.BooleanVar(master=self.root, value=False)
        owner.start_front_end_fullscreen = tk.BooleanVar(master=self.root, value=True)
        page = tk.Frame(self.root)

        def checkbox(parent, key, variable, hint):
            control = ttk.Checkbutton(parent, text=key, variable=variable)
            control.pack()
            return control

        first, second = owner.front_end_start_options(page, checkbox)
        self.assertTrue(second.instate(['disabled']))
        first.invoke()                                       # ticked: the second can be chosen
        self.assertTrue(owner.start_front_end.get())
        self.assertFalse(second.instate(['disabled']))
        first.invoke()                                       # unticked again: greyed
        self.assertTrue(second.instate(['disabled']))

    def test_the_menu_style_row_sets_the_preference(self):
        import tkinter as tk
        owner = self.owner
        owner.front_end_menu = tk.StringVar(master=self.root, value='wheel')
        owner.option_controls = []
        owner.wheel_guard = Mock()
        box = owner.front_end_menu_row(tk.Frame(self.root))
        self.assertEqual(box.get(), 'front_end_menu_wheel')
        self.assertEqual(list(box['values']), ['front_end_menu_wheel', 'front_end_menu_list'])
        box.set('front_end_menu_list')
        box.event_generate('<<ComboboxSelected>>')
        self.assertEqual(owner.front_end_menu.get(), 'list')
        self.assertIn((box, 'readonly'), owner.option_controls)        # greyed with the others while a batch runs
        owner.hint.assert_any_call(box, 'tip_front_end_menu_style')
        from retrorecomp.gui_common import INTERFACE_PREFERENCES
        self.assertIn('front_end_menu', INTERFACE_PREFERENCES)

    def test_the_pad_light_row_lights_the_pads_held_and_the_games_folders(self):
        """HOST_KIT D61: Options › Common, « Pad light »: the front-end's pads take it at once, and every console folder that exists
        keeps it in its shared settings file (the key F2 › Options writes too)."""
        import tkinter as tk
        from retrorecomp.batch import system_output
        owner = self.owner
        owner.pad_light = tk.StringVar(master=self.root, value='orange')
        owner.option_controls = []
        owner.wheel_guard = Mock()
        held = Mock()
        owner.front_end_view = SimpleNamespace(controller=held)
        owner.compiled_view = SimpleNamespace(controller=None)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            converted, never = system_output(output, 'sms'), system_output(output, 'nes')
            converted.mkdir(parents=True)
            owner.output = tk.StringVar(master=self.root, value=str(output))
            box = owner.pad_light_row(tk.Frame(self.root))
            self.assertEqual(box.get(), 'pad_light_orange')
            self.assertEqual(list(box['values']), ['pad_light_orange', 'pad_light_off', 'pad_light_leave'])
            box.set('pad_light_off')
            box.event_generate('<<ComboboxSelected>>')
            self.assertEqual(owner.pad_light.get(), 'off')
            held.light.assert_called_once_with('off')
            self.assertEqual(pad_light_in(converted / 'datas' / 'Retro-Recomp.ini'), 'off')
            self.assertFalse(never.exists())                 # a console with no games gets no folder
        self.assertIn((box, 'readonly'), owner.option_controls)
        owner.hint.assert_any_call(box, 'tip_pad_light')
        from retrorecomp.gui_common import INTERFACE_PREFERENCES
        self.assertIn('pad_light', INTERFACE_PREFERENCES)

    def test_the_start_options_are_window_preferences_never_given_to_a_converter(self):
        from retrorecomp.gui_common import INTERFACE_PREFERENCES
        self.assertIn('start_front_end', INTERFACE_PREFERENCES)
        self.assertIn('start_front_end_fullscreen', INTERFACE_PREFERENCES)


class CoverActions(unittest.TestCase):
    """A cover given in the box-art window (gui_covers) reaches the front-end's wall."""

    def test_a_cover_given_in_the_box_art_window_is_shown_on_the_wall(self):
        from retrorecomp.gui_covers import MissingCoversMixin
        owner = Mock(compiled_view=None)
        request = Mock(payload=b'png', game=game('Sonic', 'md'), key=('md', sha('mdSonic')))
        MissingCoversMixin.card_cover_shown(owner, request, 'cover_ask_ready')
        owner.front_end_view.cover_changed.assert_called_once_with(request.game)


class PadLight(unittest.TestCase):
    """HOST_KIT D61 on the converter's side: the choice, its copy into a console's settings file, the bridge's call."""

    def test_the_choice_defaults_to_dim_orange(self):
        from retrorecomp.paths import pad_light_choice
        self.assertEqual(pad_light_choice({}), 'orange')
        self.assertEqual(pad_light_choice({'pad_light': 'off'}), 'off')
        self.assertEqual(pad_light_choice({'pad_light': 'leave'}), 'leave')
        self.assertEqual(pad_light_choice({'pad_light': 'blue'}), 'orange')

    def test_a_conversion_keeps_a_choice_made_in_a_game(self):
        from retrorecomp.paths import save_game_pad_light
        with tempfile.TemporaryDirectory() as folder:
            games = Path(folder)
            base = games / 'datas' / 'Retro-Recomp.ini'
            save_game_pad_light(games, 'leave', keep=True)       # a new folder: the converter's choice
            self.assertEqual(pad_light_in(base), 'leave')
            save_game_pad_light(games, 'off', keep=True)         # after a conversion: the folder's own stays
            self.assertEqual(pad_light_in(base), 'leave')
            save_game_pad_light(games, 'off')                    # chosen again in the converter: written
            self.assertEqual(pad_light_in(base), 'off')

    def test_the_bridge_is_given_the_choice_when_it_has_the_function(self):
        from retrorecomp.player_gamepad import Controller, light_choice
        controller = object.__new__(Controller)
        controller.handle = 7
        controller.lib = SimpleNamespace(rr_player_pads_light=Mock(return_value=1))
        self.assertEqual(controller.light('off'), 1)
        controller.lib.rr_player_pads_light.assert_called_once_with(7, 1)     # RR_PAD_LIGHT_OFF
        self.assertEqual(controller.light('purple'), -1)
        controller.lib = SimpleNamespace()                                    # a bridge built before D61
        self.assertEqual(controller.light('orange'), -1)
        self.assertEqual(light_choice(SimpleNamespace(pad_light=SimpleNamespace(get=lambda: 'leave'))), 'leave')
        self.assertEqual(light_choice(SimpleNamespace()), 'orange')

    def test_the_bridge_and_the_kit_share_one_file_and_one_order(self):
        import re
        root = Path(__file__).resolve().parents[1]
        light = (root / 'native/hostkit/shell/rrhk_light.inc').read_text(encoding='utf-8')
        keys = re.search(r'rr_pad_light_keys\[RR_PAD_LIGHT_MODES\] = \{([^}]*)\}', light).group(1)
        from retrorecomp.paths import PAD_LIGHTS
        self.assertEqual(tuple(re.findall(r'"(\w+)"', keys)), PAD_LIGHTS)
        for user in ('native/player_gamepad.c', 'native/hostkit/shell/rrhk_input.c'):
            self.assertIn('rrhk_light.inc"', (root / user).read_text(encoding='utf-8'), user)
        bridge = (root / 'native/player_gamepad.c').read_text(encoding='utf-8')
        self.assertNotIn('SDL_GameControllerSetLED', bridge)                  # no second copy of the call

if __name__ == '__main__':
    unittest.main()
