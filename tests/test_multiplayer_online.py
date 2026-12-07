"""« Online games » (M2) in the Multiplayer window, driven in a withdrawn Tk window: a stand-in service holds the list (no
socket, no site), the window draws it. The rows, « Only my games », the states of the page, the « Publish » card's reasons,
the host's « asks to play » and the guest's refusal with its figure."""
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp.i18n import tr
from retrorecomp.netplay import online_list as rules
from tests import test_multiplayer_view as base
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC

ROM = bytes(range(32))


def room(**changes):
    values = dict(room='A' * 22, system='nes', identity=ROM.hex(), game='Contra', host='Lucas', converter='1.15.0',
                  seats_total=2, seats_free=1, mode='auto', kind='on_request', late=True, state='lobby', ping_max_ms=None,
                  spectators=None, watching=None, age=3, address=None)
    values.update(changes)
    return rules.Room(**values)


class FakeReader:
    def __init__(self, view=None):
        self.view, self.closed, self.stopped, self.last = view, False, False, None
        self.retried = 0

    def retry(self):
        self.retried += 1


class FakeService:
    def __init__(self, rooms=(), **view):
        values = dict(paused=False)
        values.update(view)
        self.reader = FakeReader(rules.ListView(tuple(rooms), 20, 60, **values) if rooms is not None else None)
        self.listing = self.flow = None
        self.shown = False
        self.pings, self.asks, self.published = {}, [], []

    def take_asks(self):
        asks, self.asks = self.asks, []
        return asks

    def publish(self, describe):
        self.published.append(describe)

    def unpublish(self):
        self.published.append(None)

    def close(self):
        pass


class Worker:
    def __init__(self):
        self.calls = []

    def call(self, name, **fields):
        self.calls.append((name, fields))


class OnlinePageTests(unittest.TestCase):
    setUp = base.MultiplayerWindowTest.setUp
    tearDown = base.MultiplayerWindowTest.tearDown
    window = base.MultiplayerWindowTest.window
    settle = base.MultiplayerWindowTest.settle
    feed = base.MultiplayerWindowTest.feed

    def page(self, service, language='fr'):
        with patch('tests.test_multiplayer_view.Library.hostable',
                   lambda library: [(entry, SimpleNamespace(title=entry.title, machine=entry.system, rom=ROM))
                                    for entry in library.entries]):
            view = self.window(language=language)
        view.window.deiconify()             # shown (and still invisible: keep_windows_invisible)
        view.online = service
        view.online_open()
        view.online_poll()
        self.root.update()
        return view

    def rows(self, view):
        return view.online_list.winfo_children()

    def texts(self, widget):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, tk.Label):
                found.append(child.cget('text'))
            else:
                try:
                    found.append(child.cget('text'))
                except tk.TclError:
                    pass
        return found

    def test_rows_show_console_game_players_mode_host_and_only_my_games_by_dump(self):
        theirs = room(room='B' * 22, identity='ff' * 32, game='Battletoads', host='Zoé')
        public = room(room='C' * 22, kind='public', spectators=8, watching=3, address=('81.2.69.160', 24611), host='Karl',
                      seats_free=0, state='playing')
        view = self.page(FakeService([room(), theirs, public]))
        self.assertEqual(len(self.rows(view)), 2, '« Only my games » is ticked by default: the other dump is hidden')
        view.online_mine.set(False)
        view.online_draw()
        self.assertEqual(len(self.rows(view)), 3)
        first = ' '.join(self.texts(self.rows(view)[0]))
        for part in ('Contra', 'Lucas', tr('mp_online_players', 'fr', taken=1, seats=2), tr('mp_online_mode_auto', 'fr')):
            self.assertIn(part, first)
        public_row = next(row for row in self.rows(view) if 'Karl' in ' '.join(self.texts(row)))
        words = self.texts(public_row)
        self.assertIn(tr('mp_online_watch', 'fr'), words, 'a Public room with a free watch slot offers Watch')
        self.assertNotIn(tr('mp_online_ask', 'fr'), words, 'no free seat: no Ask to play')
        self.assertIn(tr('mp_online_ping_unknown', 'fr'), ' '.join(words))

    def test_the_states_of_the_page(self):
        cases = ((FakeService([]), 'mp_online_empty'), (FakeService(None), 'mp_online_loading'),
                 (FakeService([], paused=True), 'mp_online_paused'), (FakeService([], stale=True), 'mp_online_stale'),
                 (FakeService([], newer=True), 'mp_online_newer'))
        for service, key in cases:
            view = self.page(service)
            self.assertEqual(view.online_status.cget('text'), tr(key, 'fr'), key)
            view.close()
        service = FakeService(None)
        service.reader.closed = True
        self.assertEqual(self.page(service).online_status.cget('text'), tr('mp_online_closed', 'fr'))
        service = FakeService(None)
        service.reader.stopped = True
        view = self.page(service)
        self.assertEqual(view.online_status.cget('text'), tr('mp_online_unreachable', 'fr'))
        self.assertTrue(view.online_try.winfo_manager())
        view.online_try.invoke()
        self.assertEqual(service.reader.retried, 1)

    def test_the_page_is_shown_only_while_in_front(self):
        service = FakeService([room()])
        view = self.page(service)
        self.assertTrue(service.shown)
        with patch.object(view.window, 'state', return_value='iconic'):     # minimised (review S7), never really iconified
            view.online_poll()
            self.assertFalse(service.shown, 'minimised: the list is not read')
        view.online_poll()
        self.assertTrue(service.shown)
        view.online_leave()
        view.online_poll()
        self.assertFalse(service.shown, 'another page: the list is not read')

    def test_names_from_the_site_are_plain_text(self):
        view = self.page(FakeService([room(game='{host} %s \\n', host='Lucas')]))
        view.online_mine.set(False)
        view.online_draw()
        self.assertIn('{host} %s \\n', ' '.join(self.texts(self.rows(view)[0])))


class PublishTests(unittest.TestCase):
    page = OnlinePageTests.page
    setUp = base.MultiplayerWindowTest.setUp
    tearDown = base.MultiplayerWindowTest.tearDown
    window = base.MultiplayerWindowTest.window
    settle = base.MultiplayerWindowTest.settle
    feed = base.MultiplayerWindowTest.feed

    def host(self):
        view = self.window(internet=True)
        view.mode.set('internet')
        view.confirm_internet()
        view.show('host')
        view.open_room()
        view.controller.worker = Worker()
        view.online = FakeService([])
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        view.controller.model.internet = True
        return view

    def test_publish_is_off_by_default_and_greyed_with_the_reason_until_the_room_is_reachable(self):
        view = self.host()
        model = view.controller.model
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')):
            model.set_public(None, 'forward_needed')
            self.feed(view)
            view.publish_draw()
            self.assertFalse(view.publish_on.get())
            self.assertIn('disabled', view.publish_box.state())
            self.assertEqual(view.publish_note.cget('text'), tr('mp_publish_need_port', 'fr'))
            model.set_public('86.214.33.17', 'upnp')
            model.key = base.KEY
            self.feed(view)
            view.publish_draw()
            self.assertNotIn('disabled', view.publish_box.state())
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: '')):
            view.publish_draw()
            self.assertEqual(view.publish_note.cget('text'), tr('mp_publish_need_account', 'fr'))

    def test_a_published_room_tells_the_room_its_max_ping_and_public_answers_probes(self):
        view = self.host()
        model = view.controller.model
        model.set_public('86.214.33.17', 'upnp')
        model.key = base.KEY
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')), \
                patch('retrorecomp.multiplayer_online.messagebox.askyesno', return_value=True):
            view.publish_ping.set('80')
            view.publish_on.set(True)
            view.publish_changed()
            self.assertEqual(view.controller.worker.calls[-2:], [('online_probes', {'on': False}), ('online_max_ping', {'ms': 80})])
            self.assertTrue(view.online.published)
            view.publish_kind.set('public')
            view.publish_kind_changed()
            self.assertIn(('online_probes', {'on': True}), view.controller.worker.calls)
        view.leave_room()
        self.assertFalse(view.publish_on.get(), 'the next room starts unpublished')
        self.assertIsNone(view.online.published[-1])

    def test_public_needs_an_ipv4_route(self):
        """Review S1: the list gives IPv4 addresses only; a room reachable over IPv6 alone is offered « On request »."""
        view = self.host()
        model = view.controller.model
        model.key = base.KEY
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')):
            model.set_public('2001:db8::7', 'ipv6')
            self.assertIsNone(view.publish_reason(model), 'On request: fine over IPv6')
            view.publish_kind.set('public')
            self.assertEqual(view.publish_reason(model), 'mp_publish_need_ipv4')
            model.set_public('86.214.33.17', 'upnp')
            model.key = base.KEY
            self.assertIsNone(view.publish_reason(model))

    def test_create_in_the_online_cell_opens_the_host_page_and_lists_the_room_once_it_can(self):
        """Arthur, 7 Dec 2026: « Create » beside « Browse », the room it opens goes to the list (On request)."""
        view = self.window(internet=True)
        view.mode.set('internet')
        view.confirm_internet()
        browse, create = view.online_buttons
        self.assertEqual(create.cget('text'), tr('mp_online_create', 'fr'))
        self.assertEqual(create.master, browse.master)                  # one row, the same size of button
        self.assertNotIn('disabled', create.state())
        create.invoke()
        self.assertEqual(view.current, 'host')
        view.open_room()
        view.controller.worker = Worker()
        view.online = FakeService([])
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        model = view.controller.model
        model.internet = True
        model.game = {'machine': 'nes', 'rom': 'ab' * 32, 'title': 'Contra', 'seats_max': 2, 'converter': (1, 15, 0)}
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')):
            model.set_public(None, 'forward_needed')
            view.publish_draw()
            self.assertTrue(view.publish_on.get())                      # ticked for the player, listed once it can be
            self.assertEqual(view.online.published, [])
            model.set_public('86.214.33.17', 'upnp')
            model.key = base.KEY
            view.publish_draw()
            self.assertTrue(view.online.published)
            self.assertEqual(view.publish_kind.get(), 'on_request')
            self.assertEqual(view.publish_describe()['kind'], 'on_request')
        view.leave_room()
        view.show('host')                                               # the next room, opened from « Host »: not listed
        view.open_room()
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        view.controller.model.internet = True
        view.publish_draw()
        self.assertFalse(view.publish_on.get())

    def test_local_greys_the_online_cell_with_a_hint_and_internet_brings_it_back(self):
        view = self.window(internet=True)
        self.assertEqual(view.mode.get(), 'local')
        for button in view.online_buttons:
            self.assertIn('disabled', button.state())
        self.assertEqual([hint.text() for hint in view.online_hints], [tr('mp_internet_only', 'fr')] * 2)
        view.online_create()                                            # even called, Local opens nothing
        self.assertEqual(view.current, 'entry')
        view.mode.set('internet')
        view.confirm_internet()
        for button in view.online_buttons:
            self.assertNotIn('disabled', button.state())
        self.assertEqual([hint.text() for hint in view.online_hints], ['', ''])     # no hint where it is usable
        view.mode.set('local')
        self.root.update()
        for button in view.online_buttons:
            self.assertIn('disabled', button.state())

    def test_a_local_room_is_never_listed_whatever_the_card_says(self):
        view = self.window(internet=True)
        view.show('host')
        view.open_room()
        view.controller.worker = Worker()
        view.online = FakeService([])
        self.feed(view, {'event': 'room_open', 'address': '192.168.1.20', 'port': 24611})
        model = view.controller.model
        model.game = {'machine': 'nes', 'rom': 'ab' * 32, 'title': 'Contra', 'seats_max': 2, 'converter': (1, 15, 0)}
        model.set_public('86.214.33.17', 'upnp')
        model.key = base.KEY
        self.assertFalse(model.internet)
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')):
            view.publish_on.set(True)                                   # ticked by hand, or left from somewhere
            view.publish_changed()
            view.publish_draw()
            self.assertEqual([item for item in view.online.published if item is not None], [])
            self.assertFalse(view.publish_card.winfo_ismapped())
            view.publish_snapshot = dict(view.publish_snapshot, on=True)    # even a snapshot that says yes
            self.assertIsNone(view.publish_describe())

    def test_the_play_question_opens_over_the_multiplayer_window(self):
        """Arthur, 7 Dec 2026: the ask's popup opened at the top left corner of the screen."""
        view = self.window(internet=True)
        view.window.deiconify()
        view.window.geometry('900x740+400+200')
        self.root.update()
        seen = {}

        def look(dialog):
            dialog.update()
            seen['box'] = (dialog.winfo_rootx(), dialog.winfo_rooty(), dialog.winfo_width(), dialog.winfo_height())
            dialog.destroy()
        with patch.object(view.window, 'wait_window', look):
            self.assertEqual(view.online_question('Lucas'), 'refuse')
        x, y, width, height = seen['box']
        left, top = view.window.winfo_rootx(), view.window.winfo_rooty()
        middle = (x + width / 2, y + height / 2)
        window_middle = (left + view.window.winfo_width() / 2, top + view.window.winfo_height() / 2)
        self.assertLess(abs(middle[0] - window_middle[0]), 40, seen)
        self.assertLess(abs(middle[1] - window_middle[1]), 60, seen)

    def test_every_multiplayer_message_box_names_its_window(self):
        """Each native box (proximity call, refusal, leave, block, publish) has a parent: Windows shows it over that window."""
        import ast
        from pathlib import Path
        folder = Path(__file__).resolve().parents[1] / 'retrorecomp'
        for name in ('multiplayer_view', 'multiplayer_setup', 'multiplayer_lobby', 'multiplayer_nearby', 'multiplayer_online',
                     'gui_multiplayer'):
            tree = ast.parse((folder / f'{name}.py').read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and                         isinstance(node.func.value, ast.Name) and node.func.value.id == 'messagebox':
                    self.assertIn('parent', [keyword.arg for keyword in node.keywords], f'{name}.py:{node.lineno}')

    def asks_view(self):
        from retrorecomp.netplay import internet_key
        view = self.host()
        model = view.controller.model
        model.set_public('86.214.33.17', 'upnp')
        model.key = internet_key.format_key(24611, bytes(16), ipv4='86.214.33.17')
        model.game = {'machine': 'nes', 'rom': 'ab' * 32, 'title': 'Contra', 'seats_max': 2, 'converter': (1, 15, 0)}
        answers = []
        view.online.listing = SimpleNamespace(room='R' * 22, answer=lambda ask, body: answers.append((ask, body)))
        view.app.online_blocked = ()
        view.app.remember_online_blocked = lambda tags: setattr(view.app, 'online_blocked', tuple(tags))
        return view, answers

    @staticmethod
    def ask(role='play', tag='ab' * 8, name='Lucas'):
        from retrorecomp.netplay import sealing
        _key, public = sealing.keypair(bytes(range(1, 33)))
        return rules.Ask(ask='Q' * 22, tag=tag, name=name, role=role, pubkey=public, age=1)

    def admitted(self, view):
        return [fields for name, fields in view.controller.worker.calls if name == 'online_admit']

    def test_an_accepted_ask_gets_its_own_pass_told_to_the_room_before_the_answer(self):
        view, answers = self.asks_view()
        with patch.object(type(view), 'online_question', lambda self, name: 'accept'):
            view.online_heard(self.ask())
        (admit,) = self.admitted(view)
        self.assertEqual((admit['pseudonym'], admit['role'], admit['tag'], admit['auto']), ('Lucas', 'play', 'ab' * 8, False))
        self.assertEqual(len(bytes.fromhex(admit['pass'])), 16)
        ((ask, body),) = answers
        self.assertTrue(body['accept'])
        from retrorecomp.netplay import internet_key, sealing
        private, public = sealing.keypair(bytes(range(1, 33)))
        payload = rules.open_key('R' * 22, ask, private, public, rules.unb64url(body['sealed'], *rules.SEALED_BYTES))
        invitation, passcode = internet_key.online_from_payload(payload)
        self.assertEqual(passcode.hex(), admit['pass'], 'the sealed answer carries that same pass')

    def test_a_watch_ask_in_public_is_answered_alone_and_guards_the_room(self):
        view, answers = self.asks_view()
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')), \
                patch('retrorecomp.multiplayer_online.messagebox.askyesno', return_value=True):
            view.publish_kind.set('public')
            view.publish_on.set(True)
            view.publish_changed()
            view.online_heard(self.ask(role='watch'))
        (admit,) = self.admitted(view)
        self.assertEqual((admit['role'], admit['auto']), ('watch', True))
        self.assertTrue(answers[0][1]['accept'])
        self.assertEqual(view.online_pending(), 1, 'counted against the watch slots until it arrives (N8)')

    def test_refuse_and_block_then_a_blocked_account_is_refused_without_a_question(self):
        view, answers = self.asks_view()
        with patch.object(type(view), 'online_question', lambda self, name: 'block'):
            view.online_heard(self.ask())
        self.assertEqual(view.app.online_blocked, ('ab' * 8,))
        with patch.object(type(view), 'online_question', side_effect=AssertionError('asked again')):
            view.online_heard(self.ask())
        self.assertEqual([body['accept'] for _ask, body in answers], [False, False])
        self.assertEqual(self.admitted(view), [])
        view.publish_copy(view.controller.model)
        self.assertEqual(view.publish_snapshot['blocked'], ('ab' * 8,), 'the site learns it at the next publish')

    def test_the_roster_offers_invite_to_watchers_and_block_to_listed_members(self):
        view, _answers = self.asks_view()
        model = view.controller.model
        self.feed(view, {'event': 'lobby_roster', 'revision': 2, 'phase': 'lobby', 'seats_max': 2, 'sharing': 'per_player',
                         'selection': 0, 'me': 0, 'vacant': 0,
                         'players': [{'guest': 0, 'seat': 0, 'name': 'Arthur'},
                                     {'guest': 1, 'seat': 1, 'name': 'Lucas', 'role': 'watching'}]},
                  {'event': 'listed', 'guest': 1, 'tag': 'cd' * 8, 'watch': True})
        view.show('lobby')
        view.draw_lobby(model)
        buttons = {}
        def walk(widget):
            for child in widget.winfo_children():
                try:
                    buttons[child.cget('text')] = child
                except tk.TclError:
                    pass
                walk(child)
        walk(view.seat_box)
        self.assertIn(tr('mp_invite_play', 'fr'), buttons)
        self.assertIn(tr('mp_online_block', 'fr'), buttons)
        # a row's small buttons: their corners are the row's colour, never the card's (Arthur, 7 Dec 2026)
        self.assertEqual({buttons[tr(key, 'fr')].cget('style') for key in ('mp_invite_play', 'mp_online_block')},
                         {'MpRowGold.TButton', 'MpRowSoft.TButton'})
        buttons[tr('mp_invite_play', 'fr')].invoke()
        self.assertIn(('invite_to_play', 1), view.controller.calls)
        with patch('retrorecomp.multiplayer_online.messagebox.askyesno', return_value=True):
            buttons[tr('mp_online_block', 'fr')].invoke()
        self.assertEqual(view.app.online_blocked, ('cd' * 8,))

    def test_an_unnamed_asker_is_named_in_words_in_the_room_too(self):
        """F6: the pass names the member « (invisible name) », as the list does; it fits a room's 16 characters."""
        view, _answers = self.asks_view()
        with patch.object(type(view), 'online_question', lambda self, name: 'accept'):
            view.online_heard(self.ask(name=rules.UNNAMED))
        (admit,) = self.admitted(view)
        self.assertEqual(admit['pseudonym'], tr('mp_online_unnamed', 'fr'))
        from retrorecomp.i18n import LANGUAGES
        from retrorecomp.netplay import control
        for language in LANGUAGES:
            words = tr('mp_online_unnamed', language)
            self.assertEqual(control.display_name(words), words, language)
        self.assertEqual(view.online_name('Lucas'), 'Lucas')

    def test_a_hand_edited_block_list_sends_tags_only(self):
        """F13: an entry that is not a tag never reaches the publish body (which would refuse the room)."""
        view, _answers = self.asks_view()
        view.app.online_blocked = ('ab' * 8, 'Lucas', 42, 'AB' * 8, 'cd' * 8)
        self.assertEqual(view.online_blocked(), ('ab' * 8, 'cd' * 8))

    def test_signed_in_again_with_the_box_ticked_publishes_again(self):
        """F11: a sign-out drops the listing; the next sign-in publishes the ticked room without a toggle."""
        view, _answers = self.asks_view()
        view.online.listing = None
        view.online.published.clear()
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: '')):
            view.publish_on.set(True)
            view.publish_draw()
        self.assertEqual(view.online.published, [], 'signed out: nothing published')
        with patch('retrorecomp.multiplayer_online.MultiplayerOnline.online_pseudonym', staticmethod(lambda: 'Arthur')):
            view.publish_draw()
        self.assertEqual(len(view.online.published), 1)

    def test_an_accepted_ask_joins_with_its_pass_and_only_for_its_key(self):
        """F3: the guest's half of the pass, from the accepted ask to the worker's room config."""
        view = self.window(internet=True)
        view.mode.set('internet')
        view.confirm_internet()
        for key, carried in ((base.KEY, True), (base.KEY, False)):
            view.role = None
            view.show('join')
            view.join_by.set('key')
            view.invite.set(base.KEY)
            view.online_pass = (key if carried else 'RR2-SOMETHING-ELSE', bytes(range(16)))
            view.join_room()
            room = self.started[-1]['room']
            self.assertEqual(room.get('pass'), bytes(range(16)).hex() if carried else None)
            self.assertIsNone(view.online_pass, 'used once')
            view.leave_room()

    def test_probes_one_per_address_at_the_lists_pace_and_never_once_left(self):
        """S5 and F9: one probe per address, a round per `refresh`, at most PINGS_AT_ONCE with a turning start, and the
        round stops when the page is left."""
        from retrorecomp import multiplayer_online as online
        rooms = [room(room=f'{n:022d}', kind='public', spectators=8, watching=0, address=(f'81.2.69.{n % 20 + 1}', 24611))
                 for n in range(40)]
        service = FakeService(rooms)
        probed, left = [], []

        class Now:
            def __init__(self, target, name=None, daemon=None):
                self.target = target

            def start(self):
                self.target()

        def measure(address, timeout=1.0):
            probed.append(address)
            if len(probed) == 5 and not left:
                left.append(True)
                service.shown = False             # the page is left during the first round
            return 30
        clock = {'now': 1000.0}
        import time as real_time
        with patch.object(online, 'measure_ping', measure), patch.object(online, 'threading', SimpleNamespace(Thread=Now)), \
                patch.object(online, 'time', SimpleNamespace(monotonic=lambda: clock['now'], time=real_time.time)):
            view = self.page(service)           # (never a real probe: measure_ping is the test's from here on)
            view.online_mine.set(False)
            probed.clear()
            left.clear()                        # (the page's own first poll ran a round already)
            service.shown = True
            view.online_ping_at = 0.0
            view.online_measure()
            self.assertEqual(len(probed), 5, 'stopped when the page was left')
            service.shown = True
            probed.clear()
            clock['now'] += 5
            view.online_measure()
            self.assertEqual(probed, [], 'not before the list\'s refresh (20 s)')
            clock['now'] += 20
            view.online_measure()
            self.assertEqual(len(probed), online.PINGS_AT_ONCE)
            self.assertEqual(len(set(probed)), len(probed), 'one probe per address')
            first = list(probed)
            probed.clear()
            clock['now'] += 20
            view.online_measure()
            self.assertNotEqual(probed[0], first[0], 'the next round starts further on')
        self.assertEqual(service.pings.get(rooms[0].room), 30)

    def test_the_publish_card_comes_back_and_the_right_column_scrolls_rather_than_cutting(self):
        """Arthur's room window (7 Dec 2026): the card hidden once (the room was not an Internet one yet) comes back under the
        key; the right column shows its scrollbar when its cards are taller than the window, never cuts them off."""
        view = self.host()
        view.controller.model.internet = False
        view.publish_draw()
        self.assertFalse(view.publish_card.winfo_manager())
        view.controller.model.internet = True
        view.publish_draw()
        self.assertEqual(view.publish_card.winfo_manager(), 'pack')
        self.assertEqual(view.publish_card.pack_info()['in'], view.invite_card.master)
        view.window.deiconify()
        view.show('lobby')
        view.window.minsize(1, 1)                       # below the window's own minimum, to make it overflow
        view.window.geometry('900x420')
        self.root.update()
        bar = view.right_scroller.scroll_bar
        self.assertTrue(bar.winfo_ismapped(), 'too short for the key and the publish card: a scrollbar')
        view.window.geometry('900x1400')
        self.root.update()
        self.root.update()
        self.assertFalse(bar.winfo_ismapped(), 'room for everything: no scrollbar')

    def test_the_guest_turned_away_hears_the_figure(self):
        view = self.window()
        view.show('join')
        view.role = 'guest'
        view.room_failed('150', 'too_far', gone=True)
        self.assertIn('150', view.join_status.cget('text'))


if __name__ == '__main__':
    unittest.main()
