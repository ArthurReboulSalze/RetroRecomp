"""The Multiplayer window (retrorecomp/multiplayer_view.py) driven in a withdrawn Tk window: no socket, no worker process, a
stand-in controller that records the calls and a real `LobbyModel` fed with the room's events."""
import tkinter as tk
from tkinter import ttk
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp.i18n import tr
from retrorecomp.netplay import invitation
from retrorecomp.netplay.adapters import HOTSPOT, LAN, VIRTUAL, LocalAddress
from retrorecomp.netplay.lobby_client import LobbyModel
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC

SECRET = bytes(range(16))
INVITE = invitation.format_invitation('192.168.1.20', invitation.DEFAULT_PORT, SECRET)
KEY = 'RR2-7H3QK-M9XPA-2ZD4R-V8N1C-QF6TW-K0BHS-E5MJY-4RXGT-9C'      # a stand-in Internet key (its format is the room's)
CODE = '7H3QK-M9XPA-2ZD4R-V8N1C-QF6TWK-0'


def patch_handheld(fake):
    """`handheld` faked where the window reads it: multiplayer_view's parts (docs/STANDARDS.md rule 12)."""
    return Patches(*(patch(f'retrorecomp.{module}.handheld', fake)
                     for module in ('multiplayer_common', 'multiplayer_setup', 'multiplayer_lobby')))


class Patches:
    """Several patchers started and stopped together, as one."""
    def __init__(self, *patchers):
        self.patchers = patchers

    def start(self):
        for patcher in self.patchers:
            patcher.start()

    def stop(self):
        for patcher in reversed(self.patchers):
            patcher.stop()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *details):
        self.stop()


class Controller:
    """What the window calls on a `LobbyController`, recorded; the model is the real one."""
    made = []

    def __init__(self, library):
        self.library, self.model, self.calls, self.worker = library, LobbyModel(), [], None
        Controller.made.append(self)

    def on_event(self, event):
        self.model.apply(event)

    def pick(self, entry, game_options=''):
        self.calls.append(('pick', entry.title))
        return ''

    def say(self, text):
        self.calls.append(('say', text))

    def ready(self, ready):
        self.calls.append(('ready', ready))

    def move(self, guest, seat):
        self.calls.append(('move', guest, seat))

    def set_sharing(self, mode):
        self.calls.append(('sharing', mode))

    def set_gun_mode(self, mode):
        self.calls.append(('gun_mode', mode))

    def launch(self, settings=None, need_ready=False, keep_open=False):
        self.calls.append(('launch', need_ready) + (('keep_open',) if keep_open else ()))
        return ''

    def let_in(self, guest):
        self.calls.append(('let_in', guest))

    def watch(self, guest):
        self.calls.append(('watch', guest))

    def invite_to_play(self, guest):
        self.calls.append(('invite_to_play', guest))

    def ask(self, want):
        self.calls.append(('ask', want))

    def link(self):
        with self.model.lock:
            line = dict(self.model.link) if self.model.link else None
        if line is not None:
            line['delay'] = self.delay
        return line

    delay = None


class Library:
    def __init__(self, entries):
        self.entries = entries

    def hostable(self):
        return [(entry, SimpleNamespace(title=entry.title, machine=entry.system)) for entry in self.entries]


def entry(title, system='nes'):
    return SimpleNamespace(title=title, system=system, executable=f'C:/games/{title}.exe')


class MultiplayerWindowTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()
        # The window tests name their own proven machines (« Keep seats open » shows on those only): a machine that passes the late-join
        # proof and joins the real set must not change what they say about an unproven one.
        patcher = patch('retrorecomp.netplay.late_join.PROVEN_MACHINES', frozenset())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.started, self.closed = [], []
        Controller.made.clear()
        folder = tempfile.TemporaryDirectory()          # the window's datas/logs: never the player's real Export/datas
        self.addCleanup(folder.cleanup)
        self.log_folder = Path(folder.name)

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def window(self, games=('Contra', 'Bomberman II'), language='fr', internet=False, guest_manual=None,
               addresses=lambda: ['192.168.1.20'], warning=None):
        from retrorecomp.multiplayer_view import MultiplayerWindow
        app = SimpleNamespace(tr=lambda key, **values: tr(key, language, **values), ui_font='Segoe UI', app=self.root,
                              language=language)
        if warning is not None:             # Options › « Internet warning » (a BooleanVar in the converter)
            app.internet_warning = tk.BooleanVar(self.root, value=warning)

        def host_config(address, port, name, sharing, log_dir, **internet_fields):
            return {'room': {'role': 'host', 'address': address, 'port': port, 'name': name, 'sharing': sharing,
                             **internet_fields}}, KEY if internet_fields.get('internet') else INVITE

        def guest_config(text, name, log_dir):
            if text.startswith('RR2'):
                if text != KEY:
                    error = invitation.InvitationError('typo')
                    error.code = 'typo'
                    raise error
            else:
                invitation.parse(text)
            return {'room': {'role': 'guest', 'invitation': text, 'name': name}}

        configs = (host_config, guest_config, lambda controller, config, log=None: self.started.append(config),
                   lambda controller: self.closed.append(controller))
        view = MultiplayerWindow(app, Library([entry(*title) if isinstance(title, tuple) else entry(title) for title in games]), name='Arthur', configs=configs,
                                 controller_class=Controller, addresses=addresses, hidden=True,
                                 internet=internet, guest_manual=guest_manual)
        view.log_dir = self.log_folder
        self.addCleanup(lambda: view.close())
        self.settle(view)
        return view

    def test_where_to_play_is_a_normal_height_segmented_control(self):
        # 29 Nov 2026: the rounded skin's middle became 240 px wide and the segment's picture (a square of 268 px) was its minimum
        # size, so Local and Internet were two 268 x 268 squares. The minimum is the two corners (rounded_ui.Look._element).
        view = self.window()
        view.window.update()
        for mode, button in view.mode_buttons.items():
            self.assertLessEqual(button.winfo_reqheight(), 48, mode)
            self.assertLessEqual(button.winfo_height(), 48, mode)
            self.assertGreater(button.winfo_reqwidth(), button.winfo_reqheight(), mode)     # a segment, not a square
        self.assertLessEqual(view.where_row.winfo_height(), 64)

    def test_a_closed_window_is_freed_and_reopening_leaves_nothing_behind(self):
        # A session keeps one root: the window opened and closed again and again must not stay (its variables' traces
        # held it, with its pictures, until the converter closed: tk_later.follow).
        import gc
        import re
        from retrorecomp.multiplayer_view import MultiplayerWindow

        def callbacks():
            gc.collect()
            return sum(1 for name in self.root.tk.splitlist(self.root.tk.call('info', 'commands')) if re.match(r'^[0-9]', name))
        # The windows of other tests may still be waiting for the collector in a long run (a failed or skipped test keeps its
        # frames): only the ones this test opens count.
        gc.collect()
        before = [item for item in gc.get_objects() if isinstance(item, MultiplayerWindow)]
        view = self.window()
        view.close()
        self._cleanups.pop()                        # window() asked for a close at cleanup: done here
        del view
        self.root.update()
        first = callbacks()
        for _ in range(3):
            view = self.window()
            view.close()
            self._cleanups.pop()
            del view
            self.root.update()
        self.assertEqual(callbacks(), first)
        gc.collect()
        known = {id(item) for item in before}
        self.assertEqual([item for item in gc.get_objects() if isinstance(item, MultiplayerWindow) and id(item) not in known], [])

    def settle(self, view):
        """Let the games' thread answer and the window take the model's changes (its poll, called by hand)."""
        import time
        deadline = time.monotonic() + 10
        while not view.loaded and time.monotonic() < deadline:
            view.poll()
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertTrue(view.loaded)

    def feed(self, view, *events):
        for event in events:
            view.controller.on_event(event)
        view.poll()
        self.root.update()

    @staticmethod
    def roster(players, me=None, phase='lobby', sharing='per_player'):
        return {'event': 'lobby_roster', 'revision': 1, 'phase': phase, 'seats_max': 2, 'sharing': sharing, 'selection': 1,
                'players': players, 'me': me}

    def test_host_opens_a_room_picks_and_launches_when_every_guest_is_ready(self):
        view = self.window()
        view.show('host')
        self.assertEqual(view.game_choice.get(), view.game_label(view.games[0][0]))      # sorted: Bomberman II first
        self.assertEqual(view.address.get(), '192.168.1.20')
        view.open_room()
        self.assertEqual(self.started[0]['room']['name'], 'Arthur')
        self.assertEqual(self.started[0]['room']['port'], invitation.DEFAULT_PORT)
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        self.assertEqual(view.current, 'lobby')
        self.assertIn(('pick', 'Bomberman II'), view.controller.calls)
        self.assertEqual(view.invite_shown.get(), INVITE)
        game = {'title': 'Bomberman II', 'machine': 'nes'}
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        guest = {'seat': 1, 'guest': 1, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'same'}
        self.feed(view, {'event': 'lobby_selection', 'selection': 1, 'game': game}, self.roster([host, guest]))
        rows = view.seat_values()
        self.assertEqual([row[0] for row in rows], ['P1', 'P2'])
        self.assertEqual(rows[1][3], tr('mp_check_same', 'fr'))
        # the round button: grey while Karl is not ready (a press does nothing), gold Launch once he is
        self.assertFalse(view.action.pressable)
        self.assertEqual(view.action.texts()[1], tr('mp_wait_for', 'fr', names='Karl'))
        view.action.press()
        self.assertNotIn(('launch', True), view.controller.calls)
        self.feed(view, self.roster([host, dict(guest, ready=True)]))
        self.assertTrue(view.action.pressable)
        self.assertEqual(view.action.texts(), (tr('mp_launch', 'fr').upper(), tr('mp_go_note', 'fr')))
        view.action.event_generate('<Return>')          # the keyboard (and the gamepad's focus) press it too
        view.action.focus_force()
        view.action.press()
        self.assertIn(('launch', True), view.controller.calls)
        # the match: the banner, then how it ended
        self.feed(view, self.roster([dict(host, in_match=True), dict(guest, in_match=True)], phase='playing'))
        self.assertEqual(view.banner.cget('text'), tr('mp_match_running', 'fr'))
        self.feed(view, {'event': 'lobby_back', 'match_id': 1, 'reason': 'desync'}, self.roster([host, guest]))
        self.assertEqual(view.banner.cget('text'), tr('mp_back_desync', 'fr'))

    def test_after_a_match_the_picker_offers_every_game_and_one_of_an_earlier_version_is_reconverted_from_the_room(self):
        """Arthur, 7 Dec 2026: after his Contra match the room's picker offered « Nintendo NES › Contra » only. His other exports
        carried an identity of an earlier version and were left out of the list: they are listed « (to reconvert) », and
        picking one reconverts it with the room open, then picks it."""
        from retrorecomp.netplay import lobby_check
        library = Library([entry('Contra'), entry('Bomberman II'), entry('Sonic', 'md')])
        stale = library.entries[1]
        library.hostable = lambda: [(item, lobby_check.Stale(item.system, item.title) if item is stale
                                     else SimpleNamespace(title=item.title, machine=item.system)) for item in library.entries]
        view = self.window()
        view.loaded = False
        view.found = (library.hostable(), ['192.168.1.20'])
        self.settle(view)
        view.show('host')
        view.open_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        guest = {'seat': 1, 'guest': 1, 'name': 'popcar2', 'ready': True, 'in_match': False, 'check': 'same'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Contra', 'machine': 'nes'}},
                  self.roster([dict(host, in_match=True), dict(guest, in_match=True)], phase='playing'))
        self.assertIn('disabled', view.lobby_game_box.state())          # during the match: the pick waits
        self.feed(view, {'event': 'lobby_back', 'match_id': 1, 'reason': 'game_closed'}, self.roster([host, guest]))
        self.assertNotIn('disabled', view.lobby_game_box.state())       # match over: the picker is the host's again
        self.assertEqual(list(view.lobby_console_box.cget('values')), [view.console_name('md'), view.console_name('nes')])
        view.lobby_console.set(view.console_name('nes'))
        view.fill_games(view.lobby_game_box, view.lobby_game, 'nes')
        tag = tr('mp_game_stale_tag', 'fr')
        self.assertEqual(sorted(view.lobby_game_box.cget('values')), ['Bomberman II ' + tag, 'Contra'])
        # picking the one of an earlier version: asked, reconverted with the room open, picked once written again
        report = self.log_folder / 'bomberman-report.json'
        report.write_text('{}', encoding='utf-8')
        stale.report = str(report)
        asked, picks = [], []
        view.app.reconvert_games = asked.append
        view.app.busy = False
        view.controller.pick = lambda chosen, options='': picks.append(chosen) or ('' if len(picks) > 1 else 'older')
        with patch('retrorecomp.multiplayer_lobby.messagebox.askyesno', return_value=True) as question:
            view.pick(stale)
        self.assertEqual(question.call_args.args[1], tr('mp_pick_stale_ask', 'fr', title='Bomberman II'))
        self.assertEqual(asked, [[stale]])
        view.watch_stale()
        self.assertEqual(len(picks), 1)                                 # not written again yet
        import os
        stat = report.stat()
        os.utime(report, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        view.watch_stale()
        self.assertEqual(picks, [stale, stale])                         # picked again, now of this version
        self.assertEqual(view.game_label(stale), 'Bomberman II')

    def test_a_match_that_runs_shows_who_waits_who_watches_and_lets_them_in(self):
        """Lobby 7, as the interface specialist placed it: the state in a muted label (the ask in parentheses), « Faire entrer »
        gold and « Regarder » soft right-aligned, « Inviter à jouer » on a spectator, a button that cannot act hidden, the
        count beside the room title; « Garder des places ouvertes » only on a proven machine; the guest's banner and asks."""
        from unittest import mock
        from retrorecomp.netplay import late_join
        view = self.window()
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        game = {'title': 'Bomberman II', 'machine': 'nes'}
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': True, 'in_match': False, 'check': 'same', 'role': 'none',
                'asked': 'none'}
        self.feed(view, {'event': 'lobby_selection', 'selection': 1, 'game': game}, self.roster([host]))
        self.assertFalse(view.keep_open_box.winfo_manager())                # not a proven machine: hidden, not greyed
        patcher = mock.patch.object(late_join, 'PROVEN_MACHINES', frozenset({'nes'}))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.feed(view, dict(self.roster([host]), revision=2))
        self.assertTrue(view.keep_open_box.winfo_manager())
        self.assertTrue(view.action.pressable)                              # alone, a seat kept open: gold
        self.assertEqual(view.action.texts()[1], tr('mp_go_alone_note', 'fr'))
        view.action.press()
        self.assertIn(('launch', True, 'keep_open'), view.controller.calls)
        nadia = {'seat': 1, 'guest': 1, 'name': 'Nadia', 'ready': False, 'in_match': False, 'check': 'same', 'role': 'waiting',
                 'asked': 'play'}
        karl = {'seat': 2, 'guest': 2, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'same', 'role': 'watching',
                'asked': 'none'}
        self.feed(view, dict(self.roster([dict(host, in_match=True), nadia, karl], phase='playing'), vacant=1))
        rows = {row[1]: row[2] for row in view.seat_values()}
        self.assertEqual(rows['Nadia'], tr('mp_late_waiting', 'fr') + ' ' + tr('mp_late_asks_play', 'fr'))
        self.assertEqual(rows['Karl'], tr('mp_late_watching', 'fr'))
        self.assertEqual(view.late_count.cget('text'), tr('mp_late_open_one', 'fr') + ' · ' + tr('mp_late_watchers_one', 'fr'))
        self.assertEqual(view.room_line.cget('text'), tr('mp_your_room', 'fr'))

        def buttons(name):
            row = next(row for row in view.seat_rows if row.values[1] == name)
            found = []

            def walk(widget):
                for child in widget.winfo_children():
                    if isinstance(child, ttk.Button) and child.cget('style') in ('MpRowGold.TButton', 'MpRowSoft.TButton'):
                        found.append((child.cget('text'), child.cget('style'), child))
                    walk(child)
            walk(row)
            return found
        nadia_buttons, karl_buttons = buttons('Nadia'), buttons('Karl')
        self.assertEqual([(text, style) for text, style, _ in nadia_buttons],
                         [(tr('mp_let_in', 'fr'), 'MpRowGold.TButton'), (tr('mp_let_watch', 'fr'), 'MpRowSoft.TButton')])
        self.assertEqual([(text, style) for text, style, _ in karl_buttons], [(tr('mp_invite_play', 'fr'), 'MpRowGold.TButton')])
        nadia_buttons[0][2].invoke()
        nadia_buttons[1][2].invoke()
        karl_buttons[0][2].invoke()
        self.assertEqual([call for call in view.controller.calls if call[0] in ('let_in', 'watch')],
                         [('let_in', 1), ('watch', 1), ('let_in', 2)])
        # Nadia is being let in: no seat is free any more, so nobody's « Faire entrer » / « Inviter à jouer » shows
        self.feed(view, dict(self.roster([dict(host, in_match=True), dict(nadia, role='joining', asked='none'), karl],
                                         phase='playing'), vacant=1, revision=3))
        self.assertEqual(buttons('Karl'), [])
        # her join did not go through: one muted line under her row, gone at her next change
        self.feed(view, {'event': 'late_join', 'guest': 1, 'seat': 1, 'what': 'dropped', 'reason': 'x'},
                  dict(self.roster([dict(host, in_match=True), dict(nadia, asked='none'), karl], phase='playing'), vacant=1,
                       revision=4))
        texts = [child.cget('text') for row in view.seat_rows if row.values[1] == 'Nadia' for child in row.winfo_children()[1].winfo_children()
                 if isinstance(child, tk.Label)]
        self.assertIn(tr('mp_late_dropped', 'fr'), texts)
        # review S2: a member without the same game gets no button (the host's game would spend an export for nothing)
        zoe = {'seat': 3, 'guest': 3, 'name': 'Zoé', 'ready': False, 'in_match': False, 'check': 'other', 'role': 'waiting',
               'asked': 'none'}
        self.feed(view, dict(self.roster([dict(host, in_match=True), dict(nadia, asked='none'), karl, zoe], phase='playing'),
                             vacant=1, revision=5))
        self.assertEqual(buttons('Zoé'), [])
        self.assertTrue(buttons('Nadia'))
        # review S6: a machine that takes nobody during a match offers no button and says when a newcomer plays
        patcher.stop()
        self.feed(view, dict(self.roster([dict(host, in_match=True), dict(nadia, asked='none'), karl], phase='playing'),
                             vacant=1, revision=6))
        self.assertEqual((buttons('Nadia'), buttons('Karl')), ([], []))
        self.assertEqual(view.late_count.cget('text'), tr('mp_late_next_start', 'fr'))

    def test_a_guest_who_arrives_during_a_match_waits_for_the_host_and_asks(self):
        view = self.window()
        view.show('join')
        view.invite.set(INVITE)
        view.join_room()
        self.feed(view, {'event': 'joined_room', 'guest': 1, 'capacity': 3})
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': True, 'in_match': True, 'check': 'same', 'role': 'none',
                'asked': 'none'}
        me = {'seat': 1, 'guest': 1, 'name': 'Nadia', 'ready': False, 'in_match': False, 'check': 'same', 'role': 'waiting',
              'asked': 'none'}
        from unittest import mock
        from retrorecomp.netplay import late_join
        self.feed(view, {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Bomberman II', 'machine': 'nes'}})
        self.feed(view, dict(self.roster([host, me], me=1, phase='playing'), vacant=1))
        self.assertEqual(view.banner.cget('text'), tr('mp_late_wait_host', 'fr'))
        self.assertFalse(view.ask_row.winfo_manager())                      # review S6: nes takes nobody during a match
        self.assertEqual(view.late_count.cget('text'), tr('mp_late_next_start', 'fr'))
        patcher = mock.patch.object(late_join, 'PROVEN_MACHINES', frozenset({'nes'}))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.feed(view, dict(self.roster([host, me], me=1, phase='playing'), vacant=1, revision=2))
        self.assertTrue(view.ask_row.winfo_manager())
        view.ask_buttons['play'].invoke()
        self.feed(view, dict(self.roster([host, dict(me, asked='play')], me=1, phase='playing'), vacant=1, revision=3))
        self.assertIn('pressed', view.ask_buttons['play'].state())
        view.ask_buttons['play'].invoke()                                  # the same button withdraws
        self.assertEqual([call for call in view.controller.calls if call[0] == 'ask'], [('ask', 'play'), ('ask', 'none')])
        self.feed(view, dict(self.roster([host, dict(me, role='watching')], me=1, phase='playing'), vacant=1, revision=4))
        self.assertEqual(view.banner.cget('text'), tr('mp_late_watching_you', 'fr'))
        self.assertFalse(view.ask_buttons['watch'].winfo_manager())         # a spectator asks to play only
        self.feed(view, dict(self.roster([dict(host, in_match=False), dict(me, role='none')], me=1), revision=5))
        self.assertFalse(view.ask_row.winfo_manager())

    def test_a_gun_game_offers_only_the_modes_it_can_play_and_says_why(self):
        """G4 of the 28 Nov review: the host's gun choice shows the modes the worker says the game can play (gun_choices), a
        line for the missing ones (gun_note), and a refused choice is said in the chat in its own words."""
        view = self.window()
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        shown = lambda: [mode for mode, button in view.gun_buttons.items() if button.winfo_manager()]
        menacer = {'title': 'T2 - The Arcade Game', 'machine': 'md', 'gun_mode': 'turns', 'gun_choices': ['turns'],
                   'gun_note': 'mp_gun_note_no_pad'}
        self.feed(view, {'event': 'lobby_selection', 'selection': 1, 'game': menacer}, self.roster([host]))
        self.assertEqual(shown(), ['turns'])
        self.assertTrue(view.gun_note.winfo_manager())
        self.assertEqual(view.gun_note.cget('text'), tr('mp_gun_note_no_pad', 'fr'))
        duck = {'title': 'Duck Hunt', 'machine': 'nes', 'gun_mode': 'gun_and_pad', 'gun_choices': ['turns', 'gun_and_pad'],
                'gun_note': 'mp_gun_note_one_gun'}
        self.feed(view, {'event': 'lobby_selection', 'selection': 2, 'game': duck}, self.roster([host]))
        self.assertEqual(shown(), ['turns', 'gun_and_pad'])
        self.assertEqual(view.gun_note.cget('text'), tr('mp_gun_note_one_gun', 'fr'))
        older = {'title': 'Duck Hunt', 'machine': 'nes', 'gun_mode': 'turns'}     # a worker before gun_choices: the mode in force
        self.feed(view, {'event': 'lobby_selection', 'selection': 3, 'game': older}, self.roster([host]))
        self.assertEqual(shown(), ['turns'])
        self.assertFalse(view.gun_note.winfo_manager())
        self.feed(view, {'event': 'lobby_error', 'call': 'lobby_gun_mode', 'detail': 'mp_gun_refused_no_pad'})
        self.assertIn(tr('mp_gun_refused_no_pad', 'fr'), view.chat_text.get('1.0', 'end'))

    def test_other_version_names_what_differs(self):
        view = self.window()
        view.show('host')
        view.open_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        guest = {'seat': 1, 'guest': 1, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'other'}
        from retrorecomp.netplay import lobby_check
        bits = next(bit for bit, name in lobby_check.REASONS.items() if name == 'engine')
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Contra', 'machine': 'nes'}},
                  {'event': 'lobby_check', 'guest': 1, 'selection': 1, 'status': 1, 'reasons': bits}, self.roster([host, guest]))
        row = view.seat_values()[1]
        self.assertEqual(row[3], tr('mp_check_other', 'fr', parts=tr('mp_reason_engine', 'fr')))
        self.assertEqual(view.action.texts()[1], tr('mp_launch_wait_guest', 'fr'))

    def test_the_option_that_differs_is_named_on_both_sides_and_one_click_reconverts_like_the_host(self):
        """Arthur, 7 Dec 2026 (lobby 8): « Standard vidéo : PAL ici, NTSC chez l'hôte » instead of a bare « (options) »; the
        guest's « Reconvertir en NTSC » reconverts that game only, and the room checks again once it is done."""
        from retrorecomp.netplay import lobby_check
        bit = next(bit for bit, name in lobby_check.REASONS.items() if name == 'options')
        pick = {'title': 'Contra', 'machine': 'nes', 'run_options': '{"standard":"ntsc"}'}
        # the host's row of a guest
        view = self.window()
        view.show('host')
        view.open_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        guest = {'seat': 1, 'guest': 1, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'other'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_selection', 'selection': 1, 'game': pick},
                  {'event': 'lobby_check', 'guest': 1, 'selection': 1, 'status': 1, 'reasons': bit,
                   'run_options': '{"standard":"pal"}'}, self.roster([host, guest]))
        self.assertEqual(view.seat_values()[1][3], tr('mp_option_differs_guest', 'fr', option=tr('mp_option_standard', 'fr'),
                                                      here='NTSC', there='PAL', name='Karl'))
        view.close()
        # a guest's own row: named, with its button
        view = self.window()
        view.show('join')
        view.invite.set(INVITE)
        view.join_room()
        me = {'seat': 1, 'guest': 2, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'other'}
        report = self.log_folder / 'contra-report.json'
        report.write_text('{}', encoding='utf-8')
        entry = SimpleNamespace(identity='26' * 32, report=str(report), title='Contra', system='nes')
        self.feed(view, {'event': 'joined_room', 'guest': 2}, self.roster([host, me], me=2),
                  {'event': 'lobby_selection', 'selection': 1, 'game': pick})
        view.controller.answers = [{'selection': 1, 'status': 3, 'reasons': bit, 'differs': [('standard', 'pal', 'ntsc')],
                                    'entry': entry, 'run_options': '{"standard":"pal"}'}]
        view.seats_drawn = None
        self.feed(view, self.roster([host, me], me=2))
        mine = next(row for row in view.seat_rows if row.values[1].startswith('Karl'))
        self.assertEqual(mine.values[3], tr('mp_option_differs_host', 'fr', option=tr('mp_option_standard', 'fr'), here='PAL',
                                            there='NTSC'))
        self.assertTrue(view.fix_button.winfo_manager())                # under the round button, where a blocked guest looks
        self.assertEqual(view.action.caption_lines, 2)                  # its caption, the named difference, in two lines at most
        # 900 x 740 with the fix shown: both players' rows whole in the column (interface review)
        view.window.deiconify()
        view.window.geometry('900x740')
        for _ in range(3):
            self.root.update()
        canvas = view.left_scroller.scroll_canvas
        seen = canvas.winfo_rooty() + canvas.winfo_height()
        for row in view.seat_rows:
            self.assertLessEqual(row.winfo_rooty() + row.winfo_height(), seen, row.values)
        self.assertEqual(view.option_value(True), tr('front_end_yes', 'fr'))
        buttons = [view.fix_button]
        self.assertEqual([button.cget('text') for button in buttons], [tr('mp_reconvert_as', 'fr', value='NTSC')])
        asked = []
        view.app.reconvert_games = asked.append
        view.app.busy = False
        rechecked = []
        view.controller.recheck = lambda: rechecked.append(True)
        buttons[0].invoke()
        self.assertEqual((asked, view.app.reconvert_standard), ([[entry]], {'26' * 32: 'ntsc'}))
        view.watch_reconvert()
        self.assertEqual(rechecked, [])                 # not done yet: the report is the old one
        import os
        stat = report.stat()
        os.utime(report, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        view.watch_reconvert()
        self.assertEqual(rechecked, [True])             # the new export: the pick is checked again
        self.feed(view, self.roster([host, dict(me, check='same')], me=2))
        self.assertFalse(view.fix_button.winfo_manager())               # the same game now: no button
        self.assertEqual(view.action.caption_lines, 3)                  # the usual room again

    def test_a_pick_converted_with_a_forced_standard_is_said_early_with_its_button(self):
        view = self.window()
        view.show('host')
        view.open_room()
        report = self.log_folder / 'forced-report.json'
        report.write_text('{"simulation_identity": {"schema": 3, "forced": {"standard": "ntsc"}}}', encoding='utf-8')
        entry = SimpleNamespace(identity='26' * 32, report=str(report), title='Contra', system='nes')
        view.draw_forced(entry)
        self.assertTrue(view.forced_row.winfo_manager())
        texts = [child.cget('text') for child in view.forced_row.winfo_children()]
        self.assertEqual(texts, [tr('mp_forced_note', 'fr', value='NTSC'), tr('mp_reconvert_as', 'fr', value='Auto')])
        report.write_text('{"simulation_identity": {"schema": 3, "forced": {"standard": null}}}', encoding='utf-8')
        view.draw_forced(entry)
        self.assertFalse(view.forced_row.winfo_manager())          # converted in Auto: nothing to say

    def test_a_guest_with_the_exe_but_not_its_report_is_told_what_to_copy(self):
        view = self.window()
        view.show('host')
        view.open_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        guest = {'seat': 1, 'guest': 1, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'no_report'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Shooting Gallery', 'machine': 'sms'}},
                  {'event': 'lobby_check', 'guest': 1, 'selection': 1, 'status': 'no_report', 'reasons': 0}, self.roster([host, guest]))
        row = view.seat_values()[1]
        self.assertEqual(row[3], tr('mp_check_no_report', 'fr'))
        self.assertIn('datas/reports', row[3])
        self.assertNotEqual(row[3], tr('mp_check_missing', 'fr'))
        self.assertEqual(row[2], tr('mp_state_waiting', 'fr'))
        guest['check'] = 'rebuilt'
        self.feed(view, {'event': 'lobby_check', 'guest': 1, 'selection': 1, 'status': 'rebuilt', 'reasons': 0}, self.roster([host, guest]))
        self.assertEqual(view.seat_values()[1][3], tr('mp_check_rebuilt', 'fr'))

    def test_guest_pastes_an_invitation_joins_and_is_told_when_the_host_closes(self):
        view = self.window()
        view.show('join')
        view.invite.set(INVITE)
        self.assertEqual((view.join_address.get(), view.join_port.get()), ('192.168.1.20', str(invitation.DEFAULT_PORT)))
        self.assertEqual(invitation.decode_secret(view.join_code.get()), SECRET)
        view.join_port.set('24612')                     # the fields stay editable: the invitation follows them
        view.join_room()
        self.assertIn(':24612:', self.started[0]['room']['invitation'])
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        me = {'seat': 1, 'guest': 2, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'same'}
        self.feed(view, {'event': 'joined_room', 'guest': 2}, self.roster([host, me], me=2),
                  {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Contra', 'machine': 'nes'}})
        self.assertEqual(view.current, 'lobby')
        self.assertEqual(view.room_line.cget('text'), tr('mp_room_joined', 'fr', host='Arthur'))
        self.assertEqual(view.lobby_game_text.cget('text'), 'Contra')
        # the round Ready button: gold « I'm ready », then green « Ready! » at once; a second press takes it back
        self.assertEqual((view.action.state_['look'], view.action.texts()),
                         ('gold', (tr('mp_ready_go', 'fr').upper(), tr('mp_ready_note', 'fr'))))
        self.assertEqual(view.launch_hint.cget('text'), tr('mp_wait_host', 'fr'))
        view.action.press()
        self.assertEqual(view.controller.calls[-1], ('ready', True))
        self.assertEqual((view.action.state_['look'], view.action.texts()[0]), ('green', tr('mp_ready_on', 'fr').upper().replace(' !', '!')))
        self.feed(view, self.roster([host, dict(me, ready=True)], me=2))
        self.assertEqual(view.action.texts()[1], tr('mp_ready_cancel_note', 'fr'))
        view.action.press()
        self.assertEqual(view.controller.calls[-1], ('ready', False))
        self.assertEqual(view.action.state_['look'], 'gold')
        # another version of the game: blocked, and the caption says why; a press does nothing
        calls = len(view.controller.calls)
        self.feed(view, self.roster([host, dict(me, check='other')], me=2))
        self.assertEqual((view.action.state_['look'], view.action.texts()),
                         ('refused', (tr('mp_blocked', 'fr').upper(), tr('mp_ready_blocked', 'fr'))))   # every Latin word in capitals
        view.action.press()
        self.assertEqual(len(view.controller.calls), calls)
        self.feed(view, {'event': 'host_gone', 'detail': 'the host closed the room', 'code': 'closed'})
        self.assertEqual(view.current, 'join')
        self.assertEqual(view.join_status.cget('text'), tr('mp_host_closed_room', 'fr'))
        self.assertEqual(len(self.closed), 1)
        self.assertIsNone(view.role)

    def test_a_host_gone_silent_and_a_join_with_no_answer_are_said_in_the_language(self):
        view = self.window()
        view.show('join')
        view.invite.set(INVITE)
        view.join_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        self.feed(view, {'event': 'joined_room', 'guest': 1}, self.roster([host], me=1))
        self.feed(view, {'event': 'host_gone', 'detail': 'host silent for ten seconds', 'code': 'timeout'})
        self.assertEqual(view.join_status.cget('text'), tr('mp_room_lost', 'fr', detail=tr('mp_error_timeout', 'fr')))
        self.assertFalse(view.firewall_row.winfo_manager())          # it was in the room: not a firewall question
        view.join_room()
        self.feed(view, {'event': 'room_error', 'detail': 'no answer', 'code': 'unreachable'})
        self.assertEqual(view.join_status.cget('text'), tr('mp_join_failed', 'fr', detail=tr('mp_error_unreachable', 'fr')))
        self.assertTrue(view.firewall_row.winfo_manager())

    def test_the_invitation_shown_is_the_rooms_and_the_link_line_follows_the_match(self):
        view = self.window()
        view.show('host')
        view.open_room()
        bound = invitation.format_invitation('192.168.1.20', 24612, SECRET)
        view.controller.model.secret = SECRET
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24612})
        self.assertEqual(view.invite_shown.get(), bound)          # the port the room really bound
        self.assertEqual(view.link_line.cget('text'), tr('mp_link_unknown', 'fr') + ' · ' + tr('mp_path_lan', 'fr'))
        self.feed(view, {'event': 'launching', 'match_id': 1, 'tier': 'delay', 'prediction': 0})
        self.assertEqual(view.link_line.cget('text'), tr('mp_link_unknown', 'fr') + ' · ' + tr('mp_path_lan', 'fr'))
        view.controller.delay = 3                                  # the driver chose it: no event, the poll reads it
        view.poll()
        self.assertEqual(view.link_line.cget('text'), tr('mp_link_delay', 'fr', frames=3) + ' · ' + tr('mp_path_lan', 'fr'))
        self.feed(view, {'event': 'slow_link', 'delay': 9})
        self.assertEqual(view.link_line.cget('text'), tr('mp_link_slow', 'fr', frames=9) + ' · ' + tr('mp_path_lan', 'fr'))
        self.feed(view, {'event': 'launch_failed', 'detail': 'seat 2 did not start'})
        self.assertIn(tr('mp_errnote_launch_failed', 'fr'), view.chat_text.get('1.0', 'end'))

    def test_a_game_that_refused_a_host_setting_says_what_to_change(self):
        view = self.window()
        view.show('join')
        view.invite.set(INVITE)
        view.join_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        me = {'seat': 1, 'guest': 2, 'name': 'Karl', 'ready': True, 'in_match': False, 'check': 'same'}
        self.feed(view, {'event': 'joined_room', 'guest': 2}, self.roster([host, me], me=2),
                  {'event': 'match_over', 'match_id': 1, 'outcome': 'refused', 'detail': 'the game refused (1): system'},
                  {'event': 'lobby_back', 'match_id': 1, 'reason': 'error'})
        self.assertEqual(view.banner.cget('text'), tr('mp_refused_system', 'fr'))         # the Neo Geo's AES / MVS: F11
        self.assertEqual(view.chat_text.get('1.0', 'end').count(tr('mp_refused_system', 'fr')), 1)
        self.feed(view, self.roster([host, me], me=2))                                    # once per match, not per redraw
        self.assertEqual(view.chat_text.get('1.0', 'end').count(tr('mp_refused_system', 'fr')), 1)
        self.feed(view, {'event': 'launch_error', 'detail': 'the game refused (1): region'})
        self.assertIn(tr('mp_refused_setting', 'fr', setting='region'), view.chat_text.get('1.0', 'end'))
        self.assertIn('« region »', tr('mp_refused_setting', 'fr', setting='region'))
        # a later match that ended otherwise: the banner says that one
        self.feed(view, {'event': 'match_over', 'match_id': 2, 'outcome': 'ended', 'detail': ''},
                  {'event': 'lobby_back', 'match_id': 2, 'reason': 'ended'})
        self.assertEqual(view.banner.cget('text'), tr('mp_back_ended', 'fr'))

    def test_internet_needs_the_three_warnings_confirmed_and_is_local_again_at_every_opening(self):
        view = self.window(internet=True)
        self.assertEqual(view.mode.get(), 'local')
        self.assertFalse(view.warn_card.winfo_manager())
        view.mode.set('internet')
        self.root.update()
        self.assertTrue(view.warn_card.winfo_manager())
        self.assertTrue(all(button.instate(['disabled']) for button in view.choice_buttons))
        view.confirm_internet()
        self.assertFalse(view.warn_card.winfo_manager())
        self.assertFalse(any(button.instate(['disabled']) for button in view.choice_buttons if button is not view.nearby_button))
        self.assertTrue(view.nearby_button.instate(['disabled']))       # the PCs nearby are on the local network only
        view.mode.set('local')
        self.root.update()
        self.assertFalse(view.nearby_button.instate(['disabled']))
        view.close()
        again = self.window(internet=True)
        self.assertEqual((again.mode.get(), again.internet_confirmed), ('local', False))

    def test_the_call_dialog_hosts_by_default_with_the_chosen_game_or_joins(self):
        """Arthur, 7 Dec 2026: calling a PC nearby asks « Héberger » (chosen) or « Rejoindre »."""
        from retrorecomp.netplay import nearby
        view = self.window(games=('Contra', 'Bomberman II', ('Sonic', 'megadrive')))
        view.console_choice.set(view.console_name('nes'))
        view.fill_games(view.game_box, view.game_choice, 'nes', view.games_of('nes')[1][0])
        placed = []
        view.nearby_place = lambda address, presence, entry=None: placed.append((address, entry))
        presence = nearby.Presence(b'', 'Lucas')
        view.window.deiconify()
        view.window.geometry('900x740+400+200')
        self.root.update()
        dialog = view.nearby_call('192.168.1.30', presence)
        self.root.update()
        self.assertEqual(dialog.title(), tr('mp_call_dialog_title', 'fr', name='Lucas'))
        middle = dialog.winfo_rootx() + dialog.winfo_width() / 2, dialog.winfo_rooty() + dialog.winfo_height() / 2
        self.assertLess(abs(middle[0] - (view.window.winfo_rootx() + view.window.winfo_width() / 2)), 40)   # over the window
        self.assertLess(abs(middle[1] - (view.window.winfo_rooty() + view.window.winfo_height() / 2)), 60)
        self.assertEqual((dialog.role.get(), dialog.game.get()), ('host', view.game_label(view.games_of('nes')[1][0])))
        self.assertIs(view.nearby_call('192.168.1.31', presence), dialog)      # one at a time: the open one comes forward
        self.assertEqual(str(dialog.focus_lastfor()), str(dialog.call_button))     # its focus when the dialog gets it
        dialog.event_generate('<Return>')                                   # Return places the call
        self.assertEqual(placed, [('192.168.1.30', view.games_of('nes')[1][0])])
        self.assertFalse(dialog.winfo_exists())
        dialog = view.nearby_call('192.168.1.30', presence)
        dialog.game.set('')                                                 # Host with no game: Call is greyed
        self.assertIn('disabled', dialog.call_button.state())
        dialog.role.set('join')
        self.assertNotIn('disabled', dialog.call_button.state())
        dialog.go()
        self.assertEqual(placed[-1], ('192.168.1.30', None))
        empty = self.window(games=())
        dialog = empty.nearby_call('192.168.1.30', presence)
        self.assertEqual(dialog.role.get(), 'join')                     # nothing to host: « Héberger » is greyed
        dialog.destroy()

    def test_the_internet_warning_option_on_shows_the_warnings_off_goes_straight_on(self):
        """Arthur, 7 Dec 2026: Options › « Internet warning », on by default."""
        for warning in (None, True):            # no option known (an old caller), or on: the warnings, as before
            view = self.window(internet=True, warning=warning)
            view.mode.set('internet')
            self.root.update()
            self.assertTrue(view.warn_card.winfo_manager(), warning)
            self.assertTrue(all(button.instate(['disabled']) for button in view.choice_buttons))
            view.close()
        view = self.window(internet=True, warning=False)
        view.mode.set('internet')
        self.root.update()
        self.assertFalse(view.warn_card.winfo_manager())
        self.assertTrue(view.internet_ok())
        view.close()
        # read at the click: turned off in Options with the window open, the next Internet goes straight on
        view = self.window(internet=True, warning=True)
        view.app.internet_warning.set(False)
        view.mode.set('internet')
        self.root.update()
        self.assertFalse(view.warn_card.winfo_manager())
        self.assertFalse(any(button.instate(['disabled']) for button in view.choice_buttons if button is not view.nearby_button))

    def test_the_first_page_cells_wrap_their_title_and_line_at_the_smallest_width(self):
        """At 880 px the four cells' titles (« Héberger une partie ») were cut at the cell's edge."""
        for language in ('fr', 'de', 'ru'):
            view = self.window(language=language)
            view.window.deiconify()
            view.window.geometry('{}x{}'.format(*view.window.wm_minsize()))
            for _ in range(3):
                self.root.update()
            for card in view.choice_cards.winfo_children():
                for label in card.winfo_children():
                    if isinstance(label, tk.Label) and label.cget('text'):
                        right = label.winfo_x() + label.winfo_reqwidth()
                        self.assertLessEqual(right, card.winfo_width(), (language, label.cget('text')))
            view.close()

    def test_browse_and_create_are_the_same_size_and_never_leave_their_cell(self):
        """Interface review, 7 Dec 2026: « Créer » beside « Parcourir », the same size; under it when the cell is too narrow."""
        for language in ('fr', 'de', 'ru', 'it'):
            view = self.window(language=language, internet=True)
            view.window.deiconify()
            view.mode.set('internet')
            view.confirm_internet()
            for size in (view.window.wm_minsize(), (900, 740), (1300, 740)):
                view.window.geometry('{}x{}'.format(*size))
                for _ in range(3):
                    self.root.update()
                browse, create = view.online_buttons
                self.assertEqual(browse.winfo_width(), create.winfo_width(), (language, size))
                cell = browse.master.master
                for button in (browse, create):
                    right = button.winfo_rootx() + button.winfo_width()
                    self.assertLessEqual(right, cell.winfo_rootx() + cell.winfo_width(), (language, size, button.cget('text')))
            view.close()

    def test_the_first_page_explains_both_modes_and_does_not_move(self):
        """Arthur, 20 Nov 2026: Internet had no sentence under the title; each mode has its own, the page stays still."""
        for language in ('fr', 'de', 'ja'):
            view = self.window(internet=True, language=language)
            view.window.update_idletasks()
            local = (view.intro.cget('text'), view.intro.winfo_reqheight(), view.intro.winfo_manager())
            self.assertEqual(local, (tr('mp_intro', language), local[1], 'pack'))
            view.mode.set('internet')
            view.confirm_internet()
            view.window.update_idletasks()
            self.assertEqual(view.intro.winfo_manager(), 'pack')
            self.assertEqual(view.intro.cget('text'), tr('mp_intro_internet', language))
            self.assertEqual(view.intro.winfo_reqheight(), local[1], language)      # the longer one's height, both modes
            view.close()

    def test_internet_is_offered_only_when_the_room_supports_it(self):
        view = self.window(internet=False)
        self.assertTrue(view.mode_buttons['internet'].instate(['disabled']))
        view.mode.set('internet')
        self.assertEqual(view.mode.get(), 'local')

    def test_the_internet_host_shows_its_key_how_it_is_reached_and_hides_the_code(self):
        view = self.window(internet=True)
        view.mode.set('internet')
        view.confirm_internet()
        view.show('host')
        view.typed_public.set('86.214.33.17')
        self.assertFalse(view.public_field.winfo_manager())               # a fallback, folded: found by itself
        view.toggle_public()
        self.assertTrue(view.public_field.winfo_manager())
        view.open_room()
        room = self.started[0]['room']
        self.assertEqual((room['internet'], room['public_address']), (True, '86.214.33.17'))
        model = view.controller.model
        model.key, model.code, model.public, model.reach = KEY, CODE, '86.214.33.17', 'site'
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        self.assertEqual(view.invite_shown.get(), KEY)
        self.assertEqual(view.reach_line.cget('text'), tr('mp_reach_site', 'fr'))
        self.assertNotIn(CODE, view.detail_code.cget('text'))            # hidden like a password
        view.toggle_code()
        self.assertIn(CODE, view.detail_code.cget('text'))
        self.assertIn('86.214.33.17', view.detail_address.cget('text'))
        self.assertIn('86.214.33.17', view.public_line.cget('text'))
        model.reach = 'forward_needed'
        self.feed(view, {'event': 'lobby_notice', 'code': 'wrong_key_attempts'})
        self.assertEqual(view.reach_line.cget('text'), tr('mp_reach_forward', 'fr', port=24611))
        self.assertIn(tr('mp_notice_wrong_key_attempts', 'fr'), view.chat_text.get('1.0', 'end'))

    def test_the_internet_guest_joins_by_key_or_by_address_and_code(self):
        manual = []
        view = self.window(internet=True, guest_manual=lambda *values: manual.append(values) or {'room': {'role': 'guest'}})
        view.mode.set('internet')
        view.confirm_internet()
        view.show('join')
        view.invite.set(KEY[:-1] + 'X')
        view.join_room()
        self.assertEqual(view.join_status.cget('text'), tr('mp_error_key_typo', 'fr'))
        self.assertEqual(self.started, [])
        view.invite.set(KEY)
        view.join_room()
        self.assertEqual(self.started[-1]['room']['invitation'], KEY)
        view.leave_room()
        view.join_by.set('address')
        view.draw_join_form()
        view.join_address.set('86.214.33.17')
        view.join_port.set('24611')
        view.join_code.set(CODE)
        view.join_room()
        self.assertEqual(manual[0][:3], ('86.214.33.17', 24611, CODE))
        self.assertTrue(view.privacy_line.winfo_manager())

    def test_a_phrase_is_shown_in_the_windows_language(self):
        view = self.window(language='fr')
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_chat', 'sender': 1, 'name': 'Karl', 'text': 'Again?', 'phrase': 3})
        self.assertIn('Karl : On rejoue ?', view.chat_text.get('1.0', 'end'))

    def test_a_bad_invitation_is_said_and_nothing_starts(self):
        view = self.window()
        view.show('join')
        view.invite.set('rr1:lan:not-an-invitation')
        self.assertEqual(view.join_status.cget('text'), tr('mp_bad_invitation', 'fr'))
        view.join_room()
        self.assertEqual(self.started, [])

    def test_chat_lines_notices_and_the_80_character_limit(self):
        view = self.window()
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_chat', 'sender': 1, 'name': 'Karl', 'text': 'Salut !'},
                  {'event': 'lobby_notice', 'code': 'chat_too_fast'})
        shown = view.chat_text.get('1.0', 'end')
        self.assertIn('Karl : Salut !', shown)
        self.assertIn(tr('mp_notice_chat_too_fast', 'fr'), shown)
        view.chat_entry.set('x' * 100)
        self.assertEqual(len(view.chat_entry.get()), 80)
        view.chat_entry.set('  On   y va  ')
        view.send_chat()
        self.assertIn(('say', 'On y va'), view.controller.calls)
        self.assertEqual(view.chat_entry.get(), '')

    def test_closing_with_a_room_open_asks_first(self):
        view = self.window()
        view.show('host')
        view.open_room()
        with patch('retrorecomp.multiplayer_view.messagebox.askyesno', return_value=False) as asked:
            self.assertFalse(view.ask_close())
        asked.assert_called_once()
        self.assertEqual(self.closed, [])
        with patch('retrorecomp.multiplayer_view.messagebox.askyesno', return_value=True):
            self.assertTrue(view.ask_close())
        self.assertEqual(len(self.closed), 1)

    def test_closing_the_converter_says_so_in_the_room_question(self):
        """Arthur, 8 Dec 2026: the converter's X with a room open asked « Close the room? », read as closing this window only;
        he went on to the closing card and the converter closed. Asked from the converter, the question names it."""
        for role, key, own in (('host', 'mp_ask_close_app_host', 'mp_ask_leave_host'),):
            view = self.window()
            view.show('host')
            view.open_room()
            self.assertEqual(view.role, role)
            with patch('retrorecomp.multiplayer_view.messagebox.askyesno', return_value=False) as asked:
                self.assertFalse(view.ask_close(app_closing=True))
                self.assertFalse(view.ask_close())
            self.assertEqual([call.args[1] for call in asked.call_args_list], [view.tr(key), view.tr(own)])
        app = Mock(multiplayer_window=Mock(closing=False))
        from retrorecomp.gui_multiplayer import MultiplayerMixin
        MultiplayerMixin.multiplayer_room_may_close(app)
        app.multiplayer_window.ask_close.assert_called_once_with(app_closing=True)

    def test_the_console_first_then_its_games_in_the_form_and_in_the_lobby(self):
        # Arthur, 19 Nov 2026: « on est censé pouvoir choisir la console. Ça évitera de lister tous les jeux »
        view = self.window(games=(('Tetris', 'gb'), ('Contra', 'nes'), ('Tetris', 'nes'), ('Sonic 2', 'md')))
        names = list(view.console_box.cget('values'))
        self.assertEqual(names, sorted(names, key=str.casefold))
        self.assertEqual(len(names), 3)                                     # one line per console that has a game
        nes = view.console_name('nes')
        view.console_choice.set(nes)
        view.console_box.event_generate('<<ComboboxSelected>>')
        self.assertEqual(list(view.game_box.cget('values')), ['Contra', 'Tetris'])
        self.assertEqual(view.game_choice.get(), 'Contra')                  # a console chosen shows its first game
        view.game_choice.set('Tetris')
        self.assertEqual((view.chosen_entry(view.game_choice).title, view.chosen_entry(view.game_choice).system),
                         ('Tetris', 'nes'))                                 # the Tetris of the console chosen
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        self.assertEqual(view.controller.calls[-1], ('pick', 'Tetris'))
        self.feed(view, {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Tetris', 'machine': 'nes'}})
        self.assertEqual((view.lobby_console.get(), view.lobby_game.get()), (nes, 'Tetris'))
        # the lobby: another console lists its games and leaves the room's game; a chat line does not undo the choice
        view.lobby_console.set(view.console_name('md'))
        view.lobby_console_box.event_generate('<<ComboboxSelected>>')
        self.assertEqual(list(view.lobby_game_box.cget('values')), ['Sonic 2'])
        self.assertEqual(view.lobby_game.get(), tr('mp_pick_game', 'fr'))
        self.assertEqual(view.controller.calls[-1], ('pick', 'Tetris'))
        self.feed(view, {'event': 'lobby_chat', 'sender': 0, 'name': 'Arthur', 'text': 'Salut'})
        self.assertEqual(view.lobby_console.get(), view.console_name('md'))
        view.lobby_game.set('Sonic 2')
        view.lobby_game_box.event_generate('<<ComboboxSelected>>')
        self.assertEqual(view.controller.calls[-1], ('pick', 'Sonic 2'))

    def test_paste_the_key_and_one_grid_with_examples_on_the_join_page(self):
        # Arthur, 19 Nov 2026: a Paste button; « le nom est décalé »; empty fields looked like blank cells
        view = self.window(internet=True)
        view.show('join')
        self.root.update()
        self.assertTrue(view.key_field.hint.winfo_manager() == 'place')                 # an example while it is empty
        self.root.clipboard_clear()
        self.root.clipboard_append('  ' + INVITE + '\n')
        view.paste_key()
        self.assertEqual(view.invite.get(), INVITE)
        self.assertEqual(view.join_address.get(), '192.168.1.20')          # an invitation fills the fields, as typed
        self.root.update()
        self.assertFalse(view.key_field.hint.winfo_manager() == 'place')
        self.root.clipboard_clear()
        view.paste_key()
        self.assertEqual(view.join_status.cget('text'), tr('mp_clipboard_empty', 'fr'))
        self.assertEqual(view.invite.get(), INVITE)
        view.join_by.set('address')
        view.draw_join_form()
        view.join_address.set('')
        self.root.update()
        labels = [label for number, (label, _widget) in sorted(view.join_rows.items()) if label.winfo_manager()]
        self.assertEqual([label.cget('text') for label in labels],
                         [tr(key, 'fr') for key in ('mp_host_address', 'mp_port', 'mp_code', 'mp_name')])
        self.assertEqual({int(label.grid_info()['column']) for label in labels}, {0})      # one column of labels
        self.assertEqual({int(view.join_rows[n][1].grid_info()['column']) for n in (1, 2, 3, 4)}, {1})  # and of fields
        self.assertEqual(view.join_address_field.hint.cget('text'), '192.168.1.20')
        self.assertTrue(view.join_address_field.hint.winfo_manager() == 'place')
        view.mode.set('internet')
        view.confirm_internet()
        self.assertEqual(view.join_address_field.hint.cget('text'), '203.0.113.7')

    def test_the_mode_chip_goes_back_to_the_choice_and_asks_with_a_room_open(self):
        view = self.window()
        view.show('host')
        self.assertTrue(view.change_mode())
        self.assertEqual(view.current, 'entry')
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        self.assertEqual(view.current, 'lobby')
        with patch('retrorecomp.multiplayer_view.messagebox.askyesno', return_value=False) as asked:
            self.assertFalse(view.change_mode())
        asked.assert_called_once()
        self.assertEqual((view.current, self.closed), ('lobby', []))
        with patch('retrorecomp.multiplayer_view.messagebox.askyesno', return_value=True):
            self.assertTrue(view.change_mode())
        self.assertEqual((view.current, len(self.closed), view.role), ('entry', 1, None))

    def test_the_internet_lobby_says_the_address_found_or_not_and_offers_typing_only_then(self):
        view = self.window(internet=True)
        view.mode.set('internet')
        view.confirm_internet()
        view.show('host')
        view.open_room()
        model = view.controller.model
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        model.set_public(None, 'probing')
        self.feed(view)
        self.assertIn(tr('mp_public_searching', 'fr'), view.public_line.cget('text'))
        self.assertFalse(view.manual_row.winfo_manager())
        model.set_public('86.214.33.17', 'upnp')
        self.feed(view)
        self.assertIn('86.214.33.17', view.public_line.cget('text'))
        self.assertFalse(view.manual_row.winfo_manager())                 # found: typing stays behind the fold
        self.assertTrue(view.manual_fold.winfo_manager())
        view.toggle_manual()
        self.assertTrue(view.manual_row.winfo_manager())
        view.toggle_manual()
        model.set_public(None, 'waiting')
        self.feed(view)
        self.assertIn(tr('mp_public_not_found', 'fr'), view.public_line.cget('text'))
        self.assertEqual(view.reach_line.cget('text'), tr('mp_reach_none', 'fr'))
        self.assertTrue(view.manual_row.winfo_manager())                  # not found: offered at once

    def test_the_hosts_control_choice_is_always_shown(self):
        view = self.window()
        view.show('host')
        view.open_room()
        guests = [{'seat': 1, 'guest': 1, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'same'},
                  {'seat': 2, 'guest': 2, 'name': 'Léa', 'ready': False, 'in_match': False, 'check': 'same'}]
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  dict(self.roster([host] + guests), seats_max=4))
        self.assertTrue(view.mode_frame.winfo_manager())
        self.assertFalse(hasattr(view, 'more_link'))
        view.lobby_sharing_buttons['everyone'].invoke()
        self.assertEqual(view.controller.calls[-1], ('sharing', 'everyone'))
        moves = [w for row in view.seat_rows for w in row.winfo_children() for b in w.winfo_children()
                 if isinstance(b, ttk.Button)]
        self.assertEqual(len(moves), 4)                                   # two guests: up and down on each row

    def test_a_handheld_greys_one_controller_per_player_with_why(self):
        # Arthur, 19 Nov 2026: visible, greyed, « arrive avec le câble link, dans la prochaine version » (a handheld whose link is not proven)
        from retrorecomp import multiplayer_view
        unproven = patch_handheld(lambda machine: (machine == 'gb', False))
        unproven.start()
        self.addCleanup(unproven.stop)
        view = self.window(games=(('Tetris', 'gb'), ('Contra', 'nes')))
        view.show('host')
        view.console_choice.set(view.console_name('gb'))
        view.console_box.event_generate('<<ComboboxSelected>>')
        self.assertTrue(view.sharing_buttons['per_player'].instate(['disabled']))
        self.assertTrue(view.sharing_note.winfo_manager())
        self.assertEqual(view.sharing.get(), 'everyone')
        self.assertEqual(view.sharing_note.cget('text'), tr('mp_sharing_handheld', 'fr'))
        view.console_choice.set(view.console_name('nes'))
        view.console_box.event_generate('<<ComboboxSelected>>')
        self.assertFalse(view.sharing_buttons['per_player'].instate(['disabled']))
        self.assertFalse(view.sharing_note.winfo_manager())
        # the lobby: a handheld picked with « per player » in the room moves it to « Everyone » once, greyed with why
        view.open_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Tetris', 'machine': 'gb'}},
                  self.roster([host]))
        self.assertTrue(view.lobby_sharing_buttons['per_player'].instate(['disabled']))
        self.assertTrue(view.lobby_sharing_note.winfo_manager())
        self.assertEqual(view.controller.calls.count(('sharing', 'everyone')), 1)
        self.feed(view, {'event': 'lobby_chat', 'sender': 0, 'name': 'Arthur', 'text': 'Salut'})
        self.assertEqual(view.controller.calls.count(('sharing', 'everyone')), 1)

    def test_a_relaunch_says_the_host_changed_an_option(self):
        view = self.window()
        view.show('host')
        view.open_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_back', 'match_id': 1, 'reason': 'relaunch'}, self.roster([host]))
        self.assertEqual(view.banner.cget('text'), tr('mp_back_relaunch', 'fr'))
        self.feed(view, self.roster([dict(host, in_match=True)], phase='launching'))
        self.assertEqual(view.banner.cget('text'), tr('mp_match_running', 'fr'))   # it starts again at once

    def test_turns_say_who_holds_the_controller_and_the_host_gives_it_or_switches(self):
        # session ABI 9 (38f53024): the holder comes from the worker's status, the names from the launch
        view = self.window()
        view.show('host')
        view.open_room()
        controller = view.controller
        given, modes = [], []
        controller.pass_token = given.append
        controller.set_share_mode = modes.append
        controller.worker = SimpleNamespace(status={'sharing': 'turns', 'token': 1})
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': True, 'in_match': True, 'check': 'none'}
        karl = {'seat': 1, 'guest': 1, 'name': 'Karl', 'ready': True, 'in_match': True, 'check': 'same'}
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611},
                  {'event': 'lobby_launch', 'match_id': 1, 'seats': 2, 'names': ['Arthur', 'Karl'], 'sharing': 'turns'},
                  self.roster([host, karl], phase='playing', sharing='turns'))
        self.assertTrue(view.turn_row.winfo_manager())
        self.assertEqual(view.turn_line.cget('text'), tr('mp_turn_holder', 'fr', name='Karl'))
        buttons = [w for w in view.turn_actions.winfo_children() if isinstance(w, ttk.Button)]
        self.assertEqual([b.cget('text') for b in buttons], ['P1 Arthur', tr('mp_turn_to_everyone', 'fr')])
        buttons[0].invoke()
        buttons[1].invoke()
        from retrorecomp.netplay import seat_map
        self.assertEqual((given, modes), ([0], [seat_map.SHARED_ALL]))
        controller.worker.status = {'sharing': 'turns', 'token': 0}       # the pass came back: the host holds it
        view.draw_turns()
        self.assertEqual(view.turn_line.cget('text'), tr('mp_turn_you', 'fr'))
        self.feed(view, self.roster([dict(host, in_match=False), dict(karl, in_match=False)]))   # back in the lobby
        self.assertFalse(view.turn_row.winfo_manager())

    def test_a_firewall_that_blocks_guests_is_said_to_the_host_while_it_lasts(self):
        view = self.window()
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        self.assertFalse(view.firewall_host.winfo_manager())
        view.controller.model.set_firewall('blocked', 'no inbound rule')
        self.feed(view)
        self.assertTrue(view.firewall_host.winfo_manager())
        self.assertIn(tr('mp_notice_firewall_blocked', 'fr'), view.chat_text.get('1.0', 'end'))
        view.controller.model.set_firewall('open')
        self.feed(view)
        self.assertFalse(view.firewall_host.winfo_manager())

    def test_the_host_sees_each_adapter_and_the_room_takes_the_address(self):
        found = [LocalAddress('192.168.1.58', 'Ethernet 2', LAN, gateway=True),
                 LocalAddress('192.168.137.1', 'Wi-Fi 2', HOTSPOT), LocalAddress('172.25.224.1', 'vEthernet (WSL)', VIRTUAL)]
        view = self.window(addresses=lambda: found)
        shown = view.address_box.cget('values')
        self.assertEqual(shown[0], '192.168.1.58   ·   Ethernet 2')
        self.assertEqual(shown[1], f"192.168.137.1   ·   Wi-Fi 2 ({tr('mp_adapter_hotspot', 'fr')})")
        self.assertIn(tr('mp_adapter_virtual', 'fr'), shown[2])
        self.assertEqual(view.address.get(), shown[0])
        view.address.set(shown[1])
        view.show('host')
        view.open_room()
        self.assertEqual(self.started[0]['room']['address'], '192.168.137.1')

    def test_a_hotspot_started_while_the_host_page_is_open_is_listed(self):
        found = []
        view = self.window(addresses=lambda: list(found))
        view.show('host')
        self.assertEqual(view.host_status.cget('text'), tr('mp_no_address', 'fr'))
        self.assertTrue(view.open_button.instate(['disabled']))
        found.append(LocalAddress('10.42.0.1', 'wlan0', HOTSPOT))
        self.reread(view)
        self.assertEqual((view.host_status.cget('text'), view.networks[view.address.get()]), ('', '10.42.0.1'))
        self.assertTrue(view.open_button.instate(['!disabled']))
        # a network with a gateway appears: taken, as nobody chose; once the player chose, the choice stays
        found.insert(0, LocalAddress('192.168.1.7', 'eth0', LAN, gateway=True))
        self.reread(view)
        self.assertEqual(view.networks[view.address.get()], '192.168.1.7')
        view.address_box.event_generate('<<ComboboxSelected>>')
        found.insert(0, LocalAddress('192.168.1.8', 'eth1', LAN, gateway=True))
        self.reread(view)
        self.assertEqual(view.networks[view.address.get()], '192.168.1.7')

    @staticmethod
    def reread(view):
        view.addresses_at = 0
        view.refresh_addresses()
        view.addresses_thread.join(5)
        view.refresh_addresses()

    def test_the_firewalls_reason_is_said_in_plain_words_in_every_language(self):
        from retrorecomp.i18n import LANGUAGES, STRINGS
        from retrorecomp.multiplayer_view import FIREWALL_CAUSES
        from retrorecomp.netplay import firewall_check
        self.assertEqual(set(FIREWALL_CAUSES), set(firewall_check.CAUSES) - {'no_rule'})
        for language in LANGUAGES:
            for cause, key in FIREWALL_CAUSES.items():
                self.assertIn(key, STRINGS)
                self.assertNotIn('{', tr(key, language, network=tr('mp_network_public', language)))
        view = self.window()
        view.show('host')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        view.controller.model.set_firewall('blocked', 'x', 'profile', 'public')
        self.feed(view)
        self.assertEqual(view.firewall_line.cget('text'), tr('mp_fw_profile', 'fr', network=tr('mp_network_public', 'fr')))
        view.controller.model.set_firewall('doubt', 'x', 'no_profile')
        self.feed(view)
        self.assertTrue(view.firewall_host.winfo_manager())
        self.assertEqual(view.firewall_line.cget('text'), tr('mp_fw_no_profile', 'fr'))
        self.assertEqual(view.chat_text.get('1.0', 'end').count(tr('mp_notice_firewall_blocked', 'fr')), 1)   # a doubt: no notice
        view.controller.model.set_firewall('unknown')
        self.feed(view)
        self.assertFalse(view.firewall_host.winfo_manager())

    def test_a_handheld_with_its_link_proven_offers_the_link_cable(self):
        # Arthur, 20 Nov 2026: three modes on every machine; on a handheld with a cable « one controller per player » keeps
        # its name and value and says under it that it plays through the link cable (the room plays it so: seat_map.effective)
        from retrorecomp import multiplayer_view
        view = self.window(games=(('Tetris', 'gb'), ('Contra', 'nes')))
        view.show('host')
        view.console_choice.set(view.console_name('gb'))
        with patch_handheld(lambda machine: (machine == 'gb', machine == 'gb')):
            view.console_box.event_generate('<<ComboboxSelected>>')
            per_player = view.sharing_buttons['per_player']
            self.assertFalse(per_player.instate(['disabled']))
            self.assertEqual(per_player.cget('text'), tr('mp_sharing_per_player', 'fr'))
            self.assertEqual(str(per_player.cget('value')), 'per_player')
            self.assertEqual(set(view.sharing_buttons), {'per_player', 'everyone', 'turns'})     # never a fourth mode
            self.assertTrue(view.sharing_note.link_help.winfo_manager())
            self.assertEqual(view.sharing_note.link_help.cget('text'), tr('mp_sharing_link_help', 'fr'))
            self.assertFalse(view.sharing_note.winfo_manager())
            per_player.invoke()
            view.draw_host_sharing()
            self.assertEqual(view.sharing.get(), 'per_player')
            view.open_room()
            self.assertEqual(self.started[-1]['room']['sharing'], 'per_player')
            view.leave_room()
        view.console_choice.set(view.console_name('nes'))
        view.console_box.event_generate('<<ComboboxSelected>>')
        self.assertEqual(view.sharing_buttons['per_player'].cget('text'), tr('mp_sharing_per_player', 'fr'))
        self.assertEqual(view.sharing.get(), 'per_player')                        # another console: one pad per player
        self.assertFalse(view.sharing_note.link_help.winfo_manager())
        # without the flag: greyed with why, as before
        with patch_handheld(lambda machine: (machine == 'gb', False)):
            view.console_choice.set(view.console_name('gb'))
            view.console_box.event_generate('<<ComboboxSelected>>')
            self.assertTrue(view.sharing_buttons['per_player'].instate(['disabled']))
            self.assertTrue(view.sharing_note.winfo_manager())

    def test_the_lobby_shows_three_modes_and_the_cable_note_follows_the_console_chosen(self):
        # Arthur, 20 Nov 2026: « Link cable » was offered with the PlayStation chosen; three modes everywhere, the cable is
        # a note under one controller per player on GB, GG and GBA only
        view = self.window(games=(('Mario Kart', 'gba'), ('Tekken 3', 'psx')))
        view.show('host')
        view.console_choice.set(view.console_name('gba'))
        view.console_box.event_generate('<<ComboboxSelected>>')
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        self.feed(view, {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Mario Kart', 'machine': 'gba'}},
                  self.roster([host], sharing='link'))                 # the room says what it plays: the cable
        buttons = view.lobby_sharing_buttons
        self.assertEqual(set(buttons), {'per_player', 'everyone', 'turns'})
        self.assertEqual(view.lobby_sharing.get(), 'per_player')
        self.assertEqual(buttons['per_player'].cget('text'), tr('mp_sharing_per_player', 'fr'))
        self.assertTrue(view.lobby_sharing_note.link_help.winfo_manager())
        view.lobby_console.set(view.console_name('psx'))
        view.lobby_console_box.event_generate('<<ComboboxSelected>>')
        self.assertFalse(view.lobby_sharing_note.link_help.winfo_manager())     # the PlayStation: no cable
        self.feed(view, self.roster([host], sharing='link'))                    # a poll keeps the console chosen
        self.assertFalse(view.lobby_sharing_note.link_help.winfo_manager())
        self.assertEqual(view.lobby_sharing.get(), 'per_player')

    def test_the_link_is_offered_from_the_profiles_link_seats(self):
        from retrorecomp import multiplayer_view
        from types import SimpleNamespace as NS
        profiles = {'gb': NS(netplay_shared_only=True, netplay_link_seats=2), 'gg': NS(netplay_shared_only=True),
                    'nes': NS(netplay_shared_only=False, netplay_link_seats=0)}
        with patch('retrorecomp.systems.get_profile', lambda machine: profiles[machine]):
            self.assertEqual(multiplayer_view.handheld('gb'), (True, True))
            self.assertEqual(multiplayer_view.handheld('gg'), (True, False))      # no seats given yet: greyed
            self.assertEqual(multiplayer_view.handheld('nes'), (False, False))

    def test_a_guest_ready_automatically_once_per_pick(self):
        remembered = []
        view = self.window()
        view.app.remember_multiplayer = lambda **values: remembered.append(values)
        view.show('join')
        view.invite.set(INVITE)
        view.join_room()
        host = {'seat': 0, 'guest': 0, 'name': 'Arthur', 'ready': False, 'in_match': False, 'check': 'none'}
        me = {'seat': 1, 'guest': 2, 'name': 'Karl', 'ready': False, 'in_match': False, 'check': 'same'}
        self.feed(view, {'event': 'joined_room', 'guest': 2}, self.roster([host, me], me=2),
                  {'event': 'lobby_selection', 'selection': 1, 'game': {'title': 'Contra', 'machine': 'nes'}})
        self.assertTrue(view.auto_ready_box.winfo_manager())
        self.assertNotIn(('ready', True), view.controller.calls)
        view.auto_ready.set(True)
        view.auto_ready_changed()
        self.assertEqual(remembered, [{'auto_ready': True}])
        self.feed(view)
        self.assertEqual(view.controller.calls.count(('ready', True)), 1)  # ticked with a pick this PC has: ready now
        self.feed(view, self.roster([host, dict(me, ready=True)], me=2))
        view.action.press()                                                # the player takes it back for this pick
        self.feed(view, self.roster([host, me], me=2))
        self.assertEqual(view.controller.calls.count(('ready', True)), 1)
        self.feed(view, {'event': 'lobby_selection', 'selection': 2, 'game': {'title': 'Contra', 'machine': 'nes'}},
                  dict(self.roster([host, dict(me, check='asking')], me=2), selection=2))
        self.assertEqual(view.controller.calls.count(('ready', True)), 1)  # not before this PC found the game
        self.feed(view, dict(self.roster([host, me], me=2), selection=2))
        self.assertEqual(view.controller.calls.count(('ready', True)), 2)  # a new pick: ready again by itself

    def test_no_game_to_host(self):
        view = self.window(games=())
        self.assertEqual(view.console_choice.get(), tr('mp_games_none', 'fr'))
        self.assertEqual(view.game_choice.get(), '')
        self.assertTrue(view.open_button.instate(['disabled']))

    def test_every_language_builds_the_pages(self):
        for language in ('en', 'fr', 'it', 'es', 'de', 'ja', 'zh', 'ru'):
            with self.subTest(language=language):
                view = self.window(language=language)
                for page in ('entry', 'host', 'join', 'lobby'):
                    view.show(page)
                    self.root.update()
                view.close()

    def test_the_warning_card_toggles_a_full_repaint_with_themed_canvases(self):
        # Fedora/XWayland: the area the window grew into showed stale pixmap memory. Geometry is computed and every card and
        # canvas drawn again when the warning appears or goes; a canvas always has a colour of its own.
        from retrorecomp.multiplayer_view import BG
        view = self.window(internet=True)
        canvases = []

        def walk(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Canvas):
                    canvases.append(child)
                walk(child)
        walk(view.window)
        self.assertTrue(canvases)
        for canvas in canvases:
            self.assertTrue(str(canvas.cget('bg')).strip())
        drawn = []
        for canvas in canvases:
            if hasattr(canvas, 'draw'):
                original = canvas.draw
                canvas.draw = lambda original=original: (drawn.append(1), original())
        before = view.window._repaints
        height = view.window.winfo_reqheight()
        view.mode.set('internet')                       # the warning card is packed: the window asks for more room
        self.root.update()
        self.assertTrue(view.warn_card.winfo_ismapped() or view.warn_card.winfo_manager())
        self.assertGreater(view.window.winfo_reqheight(), height)
        self.assertGreater(view.window._repaints, before)
        self.assertTrue(drawn or not any(hasattr(c, 'draw') for c in canvases))
        self.assertEqual(view.window.winfo_reqheight(), view.window.winfo_reqheight())
        mid = view.window._repaints
        view.confirm_internet()                         # and removed again
        self.root.update()
        self.assertFalse(view.warn_card.winfo_manager())
        self.assertGreater(view.window._repaints, mid)
        self.assertFalse(view.window._repaint_pending)

    def test_repaint_gives_an_unset_canvas_the_theme_background(self):
        from retrorecomp.rounded_ui import repaint
        top = tk.Toplevel(self.root, bg='#123456')
        top.withdraw()
        canvas = tk.Canvas(top)
        canvas.pack()
        repaint(top)
        self.assertEqual(str(canvas.cget('bg')), '#123456')
        top.destroy()


class PixelButtonTests(unittest.TestCase):
    """The room's big button in pixel art (Arthur's pick A, 7 Dec 2026), checked with the interface specialist: whole pixels at any
    scale, the theme's own colours, every word readable, a focus ring, every script."""

    def setUp(self):
        from retrorecomp import themes
        self.addCleanup(themes.select, themes.select('retro'))

    def test_the_face_is_a_whole_multiple_of_its_grid_never_a_fraction(self):
        from retrorecomp.rounded_ui import PIXEL_GRID, pixel_face
        for unit in (2, 3, 4):
            picture = pixel_face(unit, 'gold', 'play', '#2a2a2a', False)
            self.assertEqual(picture.size, (PIXEL_GRID * unit,) * 2)
            for y in range(0, picture.height, unit):         # every grid pixel is a unit x unit block of one colour
                for x in range(0, picture.width, unit):
                    block = {picture.getpixel((x + dx, y + dy)) for dx in range(unit) for dy in range(unit)}
                    self.assertEqual(len(block), 1, (unit, x, y))

    def test_the_states_take_the_themes_colours_and_every_word_reads(self):
        from retrorecomp import themes
        from retrorecomp.rounded_ui import PIXEL_GRID, pixel_face, rgb, state_colours
        centre = PIXEL_GRID // 2
        for name in themes.PRESETS:
            themes.select(name)
            palette = themes.PALETTE
            for look, key in (('gold', 'gold'), ('green', 'green'), ('grey', 'disabled'), ('refused', 'error')):
                face, _ink, word = state_colours(look)
                self.assertEqual(face, palette[key], (name, look))
                picture = pixel_face(1, look, 'play', palette['card'], False)
                self.assertEqual(picture.getpixel((centre + 8, centre + 8)), rgb(palette[key]), (name, look))
                self.assertGreaterEqual(themes.contrast_ratio(word, palette['card']), 4.5, (name, look))
            self.assertEqual(state_colours('grey')[2], palette['muted'], 'waiting is information: the muted text colour')

    def test_the_focus_is_a_one_pixel_ring_in_the_themes_text_colour(self):
        from retrorecomp import themes
        from retrorecomp.rounded_ui import PIXEL_GRID, pixel_face, rgb
        ring = (PIXEL_GRID // 2, 0)
        self.assertEqual(pixel_face(1, 'gold', 'play', '#2a2a2a', True).getpixel(ring), rgb(themes.PALETTE['text']))
        self.assertEqual(pixel_face(1, 'gold', 'play', '#2a2a2a', False).getpixel(ring), rgb('#2a2a2a'))

    def test_a_latin_word_in_capitals_another_script_as_the_catalogue_writes_it(self):
        from retrorecomp.rounded_ui import shown_word
        self.assertEqual(shown_word('Prêt !'), 'PRÊT!', 'no hole before « ! » in the fixed-width pixel font')
        self.assertEqual(shown_word('Запустить'), 'Запустить', 'the font subsets hold the catalogue\'s own characters')
        self.assertEqual(shown_word('準備OK'), '準備OK')

    def test_no_word_runs_into_its_caption_in_any_language_or_state(self):
        """The interface specialist's check (7 Dec 2026): « JE SUIS PRÊT », « IN THE MATCH », « ICH BIN BEREIT » wrapped into the
        caption, and a 3-line Japanese caption ran past the canvas. Every language, every state the room shows, at 100 % and
        150 % (Linux): the word above its caption, the caption inside the canvas, and one height for every state."""
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.addCleanup(root.destroy)
        root.withdraw()
        from retrorecomp import ui_fonts
        from retrorecomp.i18n import LANGUAGES
        from retrorecomp.rounded_ui import RoundButton
        ui_fonts.load_fonts()
        states = (('gold', 'play', 'mp_launch', 'mp_go_note'), ('gold', 'tick', 'mp_ready_go', 'mp_ready_note'),
                  ('green', 'tick', 'mp_ready_on', 'mp_ready_cancel_note'), ('refused', 'stop', 'mp_blocked', 'mp_ready_blocked'),
                  ('grey', 'play', 'mp_state_playing', 'mp_launch_wait_ready'))
        for diameter in (132, 198):
            for language in LANGUAGES:
                button = RoundButton(root, diameter=diameter, bg='#2a2a2a', font=ui_fonts.family(language),
                                     caption_width=190 * diameter // 132)
                height = int(button['height'])
                for look, icon, word, caption in states:
                    button.set(look=look, icon=icon, text=tr(word, language), caption=tr(caption, language, names='ThinkPad'))
                    root.update_idletasks()
                    label, under = button.bbox('label'), button.bbox('caption')
                    where = (diameter, language, word)
                    self.assertLessEqual(label[3], under[1], where)
                    self.assertLessEqual(under[3], height, where)
                    self.assertEqual(int(button['height']), height, 'the room never jumps between states')
                # a check's detail (check_text) can be far longer: cut to the three reserved lines, with « … »
                joiner = '' if language in ('ja', 'zh') else ' '
                button.set(look='refused', icon='stop', text=tr('mp_blocked', language), caption=joiner.join(
                    [tr('mp_ready_blocked', language)] * 4))
                root.update_idletasks()
                self.assertLessEqual(button.bbox('caption')[3], height, (diameter, language, 'long caption'))
                self.assertTrue(button.texts()[1].endswith('…'), (diameter, language))
                button.destroy()

    def test_only_a_press_on_the_face_of_a_pressable_state_counts(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.addCleanup(root.destroy)
        root.withdraw()
        from retrorecomp.rounded_ui import RoundButton
        pressed = []
        button = RoundButton(root, diameter=132, bg='#2a2a2a', font='Segoe UI', command=lambda: pressed.append(1))
        self.assertEqual((button.unit, button.d), (3, 132))
        button.set(look='grey', icon='wait', text='Lancer')
        button.press()
        button.set(look='gold', icon='play', text='Lancer')
        centre = (int(button['width']) // 2, button.margin + button.d // 2)
        button.click(type('Event', (), {'x': centre[0], 'y': centre[1]}))
        button.click(type('Event', (), {'x': 0, 'y': 0}))
        self.assertEqual(pressed, [1])
        self.assertEqual(button.texts()[0], 'LANCER')


if __name__ == '__main__':
    unittest.main()
