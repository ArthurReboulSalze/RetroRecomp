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
        view.online_leave()
        view.online_poll()
        self.assertFalse(service.shown, 'another page: the list is not read')

    def test_names_from_the_site_are_plain_text(self):
        view = self.page(FakeService([room(game='{host} %s \\n', host='Lucas')]))
        view.online_mine.set(False)
        view.online_draw()
        self.assertIn('{host} %s \\n', ' '.join(self.texts(self.rows(view)[0])))


class PublishTests(unittest.TestCase):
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

    def test_the_guest_turned_away_hears_the_figure(self):
        view = self.window()
        view.show('join')
        view.role = 'guest'
        view.room_failed('150', 'too_far', gone=True)
        self.assertIn('150', view.join_status.cget('text'))


if __name__ == '__main__':
    unittest.main()
