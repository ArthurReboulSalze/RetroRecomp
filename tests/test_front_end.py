"""The front-end (retrorecomp/front_end.py, front_end_view.py): its consoles, order, grid, gamepad, memory, search and
favourites, and the view's behaviour in a hidden window (no ROM, no game, nothing written outside a temporary folder)."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from retrorecomp import front_end as fe
from retrorecomp.compiled_games import Game
from retrorecomp.systems import available_profiles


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
        # Arthur, 7 December 2026: every list of machines the window shows is alphabetical (was the registry's order); by family
        # first since 15 December 2026 (the home consoles, then the handhelds)
        from retrorecomp.console_menu import FAMILIES, family, label_key, maker, menu_label
        profiles = available_profiles()
        games = [game('Sonic', 'md'), game('Alex Kidd', 'sms'), game('Gone', 'sms', status='missing'), game('Tetris', 'gb')]
        result = fe.shelves(games, profiles)
        names = [profile.name for profile, _ in result]
        self.assertEqual(result, sorted(result, key=lambda found: (FAMILIES.index(family(found[0])), label_key(maker(found[0])),
                                                                  label_key(menu_label(found[0])))))
        self.assertEqual(names[-1], 'Game Boy')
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



    def test_l3_and_r3_held_half_a_second_quit_once_as_in_the_games(self):
        both = mask('l3', 'r3')
        pad = fe.GridPad()
        pad.update([(both, 0, 0)], 0.0)
        self.assertEqual(pad.update([(both, 0, 0)], 1.0), [], 'held when the view opened: never')
        pad.update([(0, 0, 0)], 1.1)                                             # at rest: armed
        self.assertEqual(pad.update([(both, 0, 0)], 2.0), [])
        self.assertEqual(pad.update([(both, 0, 0)], 2.0 + fe.QUIT_HOLD - 0.01), [], 'not yet')
        self.assertEqual(pad.update([(both, 0, 0)], 2.0 + fe.QUIT_HOLD), ['quit'])
        self.assertEqual(pad.update([(both, 0, 0)], 4.0), [], 'still held: once')
        self.assertEqual(pad.update([(mask('l3'), 0, 0)], 4.1), [])               # one let go
        self.assertEqual(pad.update([(both, 0, 0)], 4.2), [])
        self.assertEqual(pad.update([(both, 0, 0)], 4.2 + fe.QUIT_HOLD), ['quit'], 'pressed again, asked again')
        pad.update([(0, 0, 0)], 5.0)
        self.assertEqual(pad.update([(mask('l3'), 0, 0)], 5.1), [])
        self.assertEqual(pad.update([(mask('l3'), 0, 0)], 6.0), [], 'L3 alone: nothing')
        self.assertEqual(pad.update([(mask('l3'), 0, 0), (mask('r3'), 0, 0)], 6.1), [])
        self.assertEqual(pad.update([(mask('l3'), 0, 0), (mask('r3'), 0, 0)], 6.1 + fe.QUIT_HOLD), ['quit'],
                         'as the bridge merges the pads, L3 on one and R3 on another count too')
        pad.update([(0, 0, 0)], 7.0)
        pad.update([(both, 0, 0)], 7.1)
        self.assertEqual(pad.update([(both, 0, 0)], 7.1 + fe.QUIT_HOLD, enabled=False), [], 'a game runs: nothing')
        self.assertEqual(pad.update([(both, 0, 0)], 9.0), [], 'and still held afterwards: nothing until let go')

class PadReader(unittest.TestCase):
    """The bridge's reader of the pads (ui_bridge_front_end.pad_reader) outlives every failure (16 December 2026: a player's
    Xbox pad over Bluetooth, gone from the converter's menus until it was started again), and never spins on one."""

    def reader(self, opening, seconds=5.0, reopen=0.01, stop_after=None, rest=None):
        """Run the reader with `opening(light)` as the gamepad library; (events, first answer, its thread)."""
        import queue
        import threading
        from types import SimpleNamespace
        from unittest import mock
        from retrorecomp import ui_bridge_front_end as services

        events = []
        closing, on = threading.Event(), threading.Event()
        on.set()
        bridge = SimpleNamespace(pad_closing=closing, pad_on=on, pad_rest=rest or threading.Event(), pad_light=lambda: 'off',
                                 pad_controller=None,
                                 channel=SimpleNamespace(event=lambda name, **fields: events.append((name, fields))))
        bridge.pad_close = services.FrontEndServices.pad_close.__get__(bridge)
        bridge.pads_to_log = services.FrontEndServices.pads_to_log.__get__(bridge)
        bridge.pads_said, self.lines = {}, []
        bridge.log = self.lines.append
        self.closing = closing
        answer = queue.SimpleQueue()
        with mock.patch.object(services, 'PAD_REOPEN', reopen), mock.patch.object(services, 'PAD_EVERY', 0.001), \
                mock.patch.object(services, 'PAD_SAID', 0.0), \
                mock.patch('retrorecomp.player_gamepad.Controller', opening), mock.patch.object(services, 'record_exception') as said:
            reader = threading.Thread(target=services.FrontEndServices.pad_reader, args=(bridge, answer), daemon=True)
            reader.start()
            if stop_after is not None:
                closing.wait(stop_after)
                closing.set()
            reader.join(seconds)
        self.assertFalse(reader.is_alive())
        self.assertIsNone(bridge.pad_controller)
        self.said = said.call_count
        return events, answer.get_nowait(), reader

    def library(self, *polls, log=None):
        """A stand-in library: each poll gives the next of `polls` (an exception is raised); after the last, the reader stops."""
        import threading
        case, remaining = self, iter(polls)

        class Library:
            def __init__(self, light):
                if log is not None:
                    log.append(('open', light, threading.get_ident()))

            def poll(self):
                if log is not None:
                    log.append(('poll', threading.get_ident()))
                value = next(remaining, None)
                if value is None:
                    case.closing.set()
                    return []
                if isinstance(value, Exception):
                    raise value
                return value

            def close(self):
                if log is not None:
                    log.append(('close', threading.get_ident()))

        return Library

    def test_a_failed_poll_opens_the_library_again_and_the_pad_acts(self):
        import ctypes
        for failure in (OSError('Controller polling failed.'), ctypes.ArgumentError('bad handle'), RuntimeError('driver')):
            log = []
            events, first, reader = self.reader(self.library(failure, [(0, 0, 0)], [(mask('a'), 0, 0)], log=log))
            self.assertTrue(first, 'the window is told the library opened')
            self.assertEqual(events, [('pad_ready', {}), ('pad', {'button': 'a', 'dx': 0, 'dy': 0})],
                             'A acts once the pad was at rest again')
            self.assertEqual({entry[-1] for entry in log}, {reader.ident}, 'SDL: opened, polled and closed on one thread')
            self.assertEqual([entry[0] for entry in log if entry[0] != 'poll'], ['open', 'close', 'open', 'close'])

    def test_a_question_that_opens_waits_for_the_pad_at_rest(self):
        # review of spec/pad-quit: A held (or pressed again too soon) as a delete card opens never answers it
        import threading
        case, rest = self, threading.Event()
        a, still = [(mask('a'), 0, 0)], [(0, 0, 0)]
        polls = [still, a, 'question', a, a, still, a]

        class Library:
            def __init__(self, light):
                pass

            def poll(self):
                value = polls.pop(0) if polls else None
                if value == 'question':
                    rest.set()              # the window: a question opened (op_pad_rest); A is pressed at once, and held
                    value = still
                if value is None:
                    case.closing.set()
                    return []
                return value

            def close(self):
                pass

        events, first, _ = self.reader(Library, rest=rest)
        self.assertTrue(first)
        self.assertEqual([event for event in events if event[0] == 'pad'], [('pad', {'button': 'a', 'dx': 0, 'dy': 0})] * 2,
                         'A before the question, then A after a rest; never the A under way as it opened')
        self.assertFalse(rest.is_set(), 'taken once')

    def test_each_pad_found_is_named_once_in_the_log(self):
        case = self
        xbox, sony = ('Xbox One Controller', 'Raw Input', '045e:02ff'), ('PS4 Controller', 'HIDAPI', '054c:09cc')
        # nothing, an Xbox pad, the same with a DualShock, the Xbox pad gone, back, then a second one like it
        seen = [[], [xbox], [xbox, sony], [sony], [xbox, sony], [xbox, sony, xbox]]

        class Library:
            def __init__(self, light):
                self.at = -1

            def poll(self):
                self.at = min(self.at + 1, len(seen))
                if self.at == len(seen):
                    case.closing.set()
                    return []
                return [(0, 0, 0)]

            def close(self):
                pass

        from unittest import mock
        with mock.patch('retrorecomp.ui_bridge_front_end.pads_found', lambda library: seen[min(library.at, len(seen) - 1)]):
            self.reader(Library)
        self.assertEqual(self.lines, ['Gamepad found: Xbox One Controller (Raw Input, 045e:02ff)',
                                      'Gamepad found: PS4 Controller (HIDAPI, 054c:09cc)',
                                      'Gamepad found: Xbox One Controller (Raw Input, 045e:02ff)'],
                         'once each, not again when it comes back; a second pad of the same kind is another pad')

    def test_a_library_that_opens_and_always_fails_is_not_a_busy_loop(self):
        log = []
        failing = self.library(*[OSError('no')] * 100000, log=log)
        events, first, _ = self.reader(failing, reopen=0.05, stop_after=0.5)
        opens = sum(entry[0] == 'open' for entry in log)
        self.assertLessEqual(opens, 12, 'one opening per PAD_REOPEN')
        self.assertGreaterEqual(opens, 2, 'and it keeps trying')
        self.assertEqual(self.said, 1, 'logged once, not at every try')

    def test_a_first_opening_that_fails_is_answered_and_tried_again(self):
        working = self.library([(0, 0, 0)])
        for failure in (OSError('no library'), ImportError('no module'), ValueError('odd')):
            tries = []

            def opening(light):
                tries.append(light)
                if len(tries) == 1:
                    raise failure
                return working(light)

            working = self.library([(0, 0, 0)])
            events, first, _ = self.reader(opening)
            self.assertFalse(first, 'op_pad is answered, not left waiting')
            self.assertEqual(events, [('pad_ready', {})], 'the window is told once it opens')
            self.assertEqual(len(tries), 2)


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


class PadMessages(unittest.TestCase):
    """SDL gives an Xbox pad's buttons and sticks, and the pads plugged and unplugged, as messages to a window of its own; the
    converter's reader has no video device, whose pump reads them (20 December 2026: only the triggers of an Xbox pad worked)."""

    def test_the_reader_asks_for_sdls_joystick_thread_as_the_games_do(self):
        root = Path(__file__).resolve().parents[1]
        for user in ('tools/player_gamepad/converter_pads.c', 'native/hostkit/shell/rrhk_main.c'):
            self.assertIn('SDL_SetHintWithPriority(SDL_HINT_JOYSTICK_THREAD, "1", SDL_HINT_DEFAULT);',
                          (root / user).read_text(encoding='utf-8'), user)

    @unittest.skipUnless(os.name == 'nt', 'Windows messages')
    def test_the_message_window_is_read_while_the_reader_polls(self):
        import ctypes
        import ctypes.wintypes as w
        import threading
        from unittest import mock
        from retrorecomp.player_gamepad import Controller
        hidden = {'SDL_JOYSTICK_HIDAPI': '0', 'SDL_JOYSTICK_RAWINPUT': '0', 'SDL_XINPUT_ENABLED': '0', 'SDL_JOYSTICK_WGI': '0',
                  'SDL_DIRECTINPUT_ENABLED': '0'}              # no real pad is opened
        opened, stop, state = threading.Event(), threading.Event(), {}

        def read():
            try:
                controller = Controller()
            except (OSError, AttributeError):
                opened.set()                                    # the library is not built here
                return
            state['built'] = hasattr(controller.lib, 'rr_converter_pads_describe')
            while not stop.is_set():
                controller.poll()
                opened.set()
                stop.wait(0.02)
            controller.close()

        user = ctypes.WinDLL('user32')
        user.FindWindowExW.restype = w.HWND
        user.FindWindowExW.argtypes = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR]
        user.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, ctypes.POINTER(ctypes.c_size_t)]
        with mock.patch.dict(os.environ, hidden):
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            try:
                self.assertTrue(opened.wait(30))
                if not state.get('built'):
                    self.skipTest('the gamepad library of this version is not built')
                deadline, found = time.monotonic() + 10, None
                while found is None and time.monotonic() < deadline:      # SDL's thread makes its window as it starts
                    window = None
                    while window := user.FindWindowExW(w.HWND(-3), window, 'Message', None):
                        owner = w.DWORD()
                        user.GetWindowThreadProcessId(w.HWND(window), ctypes.byref(owner))
                        if owner.value == os.getpid():
                            found = window
                    time.sleep(0.01)
                self.assertIsNotNone(found, 'SDL made its message window')
                answer = ctypes.c_size_t()
                self.assertTrue(user.SendMessageTimeoutW(found, 0, 0, 0, 0, 10000, ctypes.byref(answer)),
                                'the messages of the pads are read')
            finally:
                stop.set()
                reader.join(10)
        self.assertFalse(reader.is_alive(), 'the library closes with its thread')


if __name__ == '__main__':
    unittest.main()
