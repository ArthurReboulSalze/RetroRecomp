"""« Visible », the Nearby page and the online list for the Rust interface (ui_bridge.py): the services of the Tk window's
multiplayer_nearby.py and multiplayer_online.py without their interface. The questions they put to the player (« Accept
Lucas? », « Lucas asks to play ») go to the window as events and come back as answers; every sentence is the window's.

« Visible » (M1): while it is on, this PC answers the searches of the PCs on its network and rings when one calls
(`mp_call`); a quiet search every SEARCH_EVERY keeps the count of the Multiplayer button's badge (`nearby_count`). A yes to a
caller who joins hands this PC's Local room over, or asks the window to open one with the game chosen on its host page
(`mp_host_choice`); a yes to a caller who hosts waits for its room (`mp_nearby_join` once it came).

Nearby page: the search (`nearby_search`), the addresses added by hand, one call at a time (`nearby_call`, its states as
`nearby_call` events). Online games (M2): the list read while its page is shown (`online_list`), an ask to play or watch
(`online_ask`, joined by its key once accepted: `online_accepted`), and the host's published room (`publish`), its asks
answered alone or by the player (`online_question`). The rules are multiplayer_services'. Nothing here changes a firewall or
a system setting."""
from __future__ import annotations

import secrets
import threading
import time

from . import multiplayer_services as services

TICK = 0.5
NO_GAME_NOTICE_S = 60
SEARCH_EVERY = 20.0
FRIENDS_MAX = 16


class NearbyServices:
    """Mixin of ui_bridge.Bridge: « Visible », Nearby and Online games (op_visible, op_nearby_*, op_online_*, op_publish)."""

    def nearby_setup(self):
        self.nearby_visible = None
        self.nearby_ident = b''
        self.nearby_heard = []              # calls heard by the transport's thread
        self.nearby_asked = {}              # question number -> call, while the player has not answered
        self.nearby_questions = 0
        self.nearby_pending = None          # a JOIN call said yes to: the room opening here is handed over once open
        self.nearby_joining = None          # a HOST call said yes to: its room is awaited
        self.nearby_told = {}               # calling PC -> when it was last said « none ready »
        self.nearby_count = 0
        self.nearby_counting = False
        self.nearby_search_at = 0.0
        self.nearby_tick_at = 0.0
        self.mp_host_choice = None          # the game chosen on the host's page (its key), no room open
        self.nearby_cancel = None           # the call placed from the Nearby page
        self.nearby_calls = 0
        self.nearby_hosting = None          # that call hosts: {'key', 'address', 'opened', 'text'}
        self.mp_online = None
        self.mp_online_shown_now = False
        self.mp_online_sent = None
        self.mp_online_flow_sent = None
        self.mp_online_pinging = False
        self.mp_online_ping_at = 0.0
        self.mp_online_ping_round = 0
        self.mp_online_asks = {}               # question number -> ask of the host's published room
        self.mp_online_pending_watch = ()
        self.publish_choices = {'on': False, 'public': False, 'watch': True, 'ping': None}
        self.publish_snapshot = None
        self.publish_sent = None
        self.mp_pass = None
        self.mp_listed_rooms = frozenset()    # the secrets of the rooms entered through the online list (mp_accepted)

    # --- « Visible » -------------------------------------------------------------------------------------------------
    def nearby_on(self) -> bool:
        return self.nearby_visible is not None

    def nearby_friends(self):
        friends = self.saved.get('nearby_friends') or ()
        return tuple(str(item) for item in friends if isinstance(item, str))[-FRIENDS_MAX:]

    def op_visible(self, on):
        """The switch: {'on': True} when at least one local network listens."""
        from .netplay import nearby_transport
        if not on:
            self.nearby_stop()
            return {'on': False}
        if self.nearby_visible is None:
            ident = secrets.token_bytes(4)
            visible = nearby_transport.Visible(services.presence_of(ident, None, ''), self.nearby_heard.append)
            try:
                bound = visible.open(services.system_addresses())
            except OSError:
                bound = []
            if not bound:
                visible.close()
                return {'on': False}
            self.nearby_visible, self.nearby_ident = visible, ident
            self.nearby_search_at = 0.0
            self.mp_poll_start()
        return {'on': True}

    def nearby_stop(self):
        visible, self.nearby_visible, self.nearby_pending, self.nearby_joining = self.nearby_visible, None, None, None
        self.nearby_asked.clear()
        if visible is not None:
            threading.Thread(target=visible.close, name='nearby-close', daemon=True).start()
        if self.nearby_count:
            self.nearby_count = 0
            self.channel.event('nearby_count', count=0)

    def nearby_room(self):
        """This PC's open Local room as host (its model), or None."""
        model = self.mp_model() if self.mp_role == 'host' else None
        return model if services.open_local_room(model) else None

    def nearby_ready_game(self):
        """The game this PC is ready to host with no room open: the one chosen on the host's page of the open window."""
        if not self.mp_window or self.mp_role is not None:
            return None
        return self.mp_entry(self.mp_host_choice) if self.mp_host_choice else None

    def op_mp_host_choice(self, key=None):
        self.mp_host_choice = key if isinstance(key, str) else None
        return {}

    def nearby_tick(self):
        visible = self.nearby_visible
        if visible is not None:
            now = time.monotonic()
            if now - self.nearby_tick_at >= TICK:
                self.nearby_tick_at = now
                model = self.nearby_room()
                visible.set_presence(services.presence_of(self.nearby_ident, model, self.mp_name))
                while self.nearby_heard:
                    call = self.nearby_heard.pop(0)
                    if visible.is_ringing(call):           # a call that ended meanwhile is not shown
                        self.nearby_ask(call)
                self.nearby_hand_over()
                self.nearby_take_room()
                if not self.nearby_counting and now - self.nearby_search_at >= SEARCH_EVERY:
                    self.nearby_search_at, self.nearby_counting = now, True
                    threading.Thread(target=self.nearby_count_work, name='nearby-count', daemon=True).start()
        self.nearby_watch_room()

    def nearby_count_work(self):
        from .netplay import nearby_transport
        try:
            heard = nearby_transport.search(services.system_addresses(), self.nearby_friends(), own=self.nearby_ident)
        except OSError:
            heard = []
        self.nearby_counting = False
        if self.nearby_visible is not None and len(heard) != self.nearby_count:
            self.nearby_count = len(heard)
            self.channel.event('nearby_count', count=self.nearby_count)

    def nearby_question(self, call, kind):
        self.nearby_questions += 1
        number = self.nearby_questions
        self.nearby_asked[number] = call
        self.channel.event('mp_call', call=number, kind=kind, name=call.shown_name(), pc=call.pc_name or '?', address=call.source,
                           game=call.game or '')

    def nearby_ask(self, call):
        """A PC calls. It hosts: asked, unless this PC is in a room already. It wants to join: with no game ready here both
        players are told so; else asked."""
        from .netplay import nearby
        if call.role == nearby.HOST:
            if self.mp_role is not None:
                self.nearby_visible.drop(call)          # in a room already: the caller hears no, this PC is not asked
            else:
                self.nearby_question(call, 'host')
            return
        if self.nearby_room() is None and self.nearby_ready_game() is None:
            self.nearby_visible.no_game(call)
            now = time.monotonic()                      # told once a minute per calling PC
            if now - self.nearby_told.get(call.source, -NO_GAME_NOTICE_S) >= NO_GAME_NOTICE_S:
                self.nearby_told[call.source] = now
                self.channel.event('mp_call_notice', key='mp_call_no_game_here', name=call.shown_name())
            return
        self.nearby_question(call, 'join')

    def op_mp_call_answer(self, call, yes):
        """The player's answer to a call. {'gone': True}: it ended while asked. A yes to a host: {'wait': name}, the window
        shows the join page. A yes to a guest: the room is handed over, or {'open': key, 'address': ...}: the window opens
        the room with that game (and tells `mp_call_opening`)."""
        number = call                                   # the question's number (`id` is the request's own)
        found, visible = self.nearby_asked.pop(number, None), self.nearby_visible
        if found is None or visible is None or not visible.is_ringing(found):
            return {'gone': True}
        if not yes:
            visible.refuse(found)
            return {}
        from .netplay import nearby
        if found.role == nearby.HOST:
            visible.accept_host(found)
            self.nearby_joining = found
            return {'wait': found.shown_name()}
        model = self.nearby_room()
        if model is not None:
            return {} if self.nearby_give(found, model) else {'notice': 'mp_call_other_network'}
        entry = self.nearby_ready_game()
        if entry is None:                               # the game was unchosen, or a room started opening, meanwhile
            visible.no_game(found)
            return {}
        self.nearby_asked[number] = found
        return {'open': entry.key, 'address': visible.call_address(found) or '', 'name': found.shown_name()}

    def op_mp_call_opening(self, call, ok):
        """The window opened (or could not open) the room a yes asked for: handed over once open."""
        number = call                                   # the question's number (`id` is the request's own)
        found, visible = self.nearby_asked.pop(number, None), self.nearby_visible
        if found is None or visible is None:
            return {}
        if ok and self.mp_role == 'host':
            visible.prepare(found)
            self.nearby_pending = found
        else:
            visible.no_game(found)                       # it could not open (its page says why): the caller is told at once
        return {}

    def nearby_give(self, call, model) -> bool:
        visible = self.nearby_visible
        if visible is None:
            return False
        if model.address[0] != visible.call_address(call):
            visible.drop(call)                          # not a refusal: the caller is not counted towards silence
            return False
        return visible.accept(call, model.invitation)

    def nearby_hand_over(self):
        call = self.nearby_pending
        if call is None:
            return
        if self.nearby_visible is None or not self.nearby_visible.is_ringing(call):
            self.nearby_pending = None
            return
        model = self.nearby_room()
        if model is None and self.mp_role is None:
            self.nearby_pending = None
            self.nearby_visible.drop(call)              # the room failed or was closed: the caller stops waiting
        elif model is not None:
            self.nearby_pending = None
            if not self.nearby_give(call, model):
                self.channel.event('mp_call_notice', key='mp_call_other_network', name=call.shown_name())

    def nearby_take_room(self):
        call, visible = self.nearby_joining, self.nearby_visible
        if call is None or visible is None:
            return
        found = visible.take_invitation(call)
        if found is None and visible.is_waiting(call):
            return
        self.nearby_joining = None
        if not self.mp_window:
            return                                      # the player closed the window: the invitation is not followed
        if found is not None:
            from .netplay import invitation
            self.channel.event('mp_nearby_join', invitation=invitation.format_invitation(found.address, found.port, found.secret))
        else:
            self.channel.event('mp_call_status', key='mp_call_none')

    # --- the Nearby page ---------------------------------------------------------------------------------------------
    def op_nearby_search(self):
        from .netplay import nearby_transport
        own = self.nearby_ident if self.nearby_visible is not None else b''
        try:
            found = nearby_transport.search(services.system_addresses(), self.nearby_friends(), own=own)
        except OSError:
            found = []
        return {'found': [{'address': address, 'name': presence.shown_name(), 'state': presence.state,
                           'machine': presence.machine, 'taken': presence.seats_taken, 'seats': presence.seats}
                          for address, presence in found]}
    op_nearby_search.background = True

    def op_nearby_add(self, address):
        """An address added by hand (Tailscale carries no broadcast), kept in the preferences."""
        from .netplay import invitation
        text = str(address or '').strip()
        if not invitation.is_lan_address(text):
            return {'error': 'mp_nearby_friend_bad'}
        friends = [item for item in self.nearby_friends() if item != text] + [text]
        self.set_preferences({'nearby_friends': friends[-FRIENDS_MAX:]})
        return {'friends': friends[-FRIENDS_MAX:]}

    def op_nearby_call(self, address, name='', key=None):
        """Call the PC at `address`: to join it, or (`key`: one of this PC's games) to host it. One call at a time: a new
        one ends the one before. Its states come as `nearby_call` events with its number."""
        from .netplay import nearby, nearby_transport
        if self.nearby_cancel is not None:
            self.nearby_cancel.set()
        self.nearby_end_hosting()
        entry = self.mp_entry(key) if key else None
        cancel = self.nearby_cancel = threading.Event()
        self.nearby_calls += 1
        number = self.nearby_calls
        hosting = self.nearby_hosting = {'key': key, 'address': None, 'opened': False, 'text': None} if entry else None
        player = str(name or '')

        def heard(state):
            if not cancel.is_set():
                self.channel.event('nearby_call', number=number, state=state, final=False)
                if state == nearby.ACCEPTED and hosting is not None and not hosting['opened']:
                    hosting['opened'] = True
                    self.channel.event('mp_nearby_host', number=number, key=key, address=hosting['address'] or '')

        def work():
            found = services.system_addresses()
            role, game, machine = nearby.JOIN, '', ''
            if hosting is not None:
                hosting['address'] = nearby_transport.local_address(found, address)
                role, game, machine = nearby.HOST, entry.title, entry.system
            state, room = nearby_transport.call(found, address, player, services.pc_name(), on_state=heard, cancel=cancel,
                                                role=role, game=game, machine=machine,
                                                room_text=(lambda: hosting['text']) if hosting is not None else None)
            if cancel.is_set():
                return
            text = None
            if state == nearby.ACCEPTED and room is not None:
                from .netplay import invitation
                text = invitation.format_invitation(room.address, room.port, room.secret)
            else:
                self.nearby_end_hosting(close=True)
            self.channel.event('nearby_call', number=number, state=state, final=True, invitation=text)
        threading.Thread(target=work, name='nearby-call', daemon=True).start()
        return {'number': number}

    def op_nearby_cancel(self):
        if self.nearby_cancel is not None:
            self.nearby_cancel.set()
        self.nearby_end_hosting()
        return {}

    def nearby_watch_room(self):
        """While a HOST call sends this PC's room: its text once open, and the end of the call once a guest came in."""
        hosting, cancel = self.nearby_hosting, self.nearby_cancel
        if hosting is None or not hosting['opened']:
            return
        model = self.mp_model() if self.mp_role == 'host' else None
        if model is None:
            if cancel is not None and hosting.get('had_room'):
                cancel.set()                            # the room was closed: nothing to send any more
            return
        hosting['had_room'] = True                      # (a room that never opened: the window cancels the call)
        if model.room == 'open' and not model.internet and model.address and model.address[0] == hosting['address']:
            hosting['text'] = model.invitation
        if any(player.get('guest') is not None for player in model.players):
            self.nearby_hosting = None
            if cancel is not None:
                cancel.set()                            # the guest came in: the room has done its work

    def nearby_end_hosting(self, close=False):
        """The HOST call is over. `close`: nobody came, and the room it opened is closed (nothing is left open)."""
        hosting, self.nearby_hosting = self.nearby_hosting, None
        if close and hosting is not None and hosting['opened'] and self.mp_role == 'host':
            model = self.mp_model()
            if model is not None and not any(player.get('guest') is not None for player in model.players):
                self.mp_leave_room()
                self.channel.event('mp_nearby_closed')

    # --- Online games ------------------------------------------------------------------------------------------------
    def mp_online_service(self):
        if self.mp_online is None:
            self.mp_online = services.OnlineService()
            self.mp_online.start()
            self.mp_poll_start()
        return self.mp_online

    def mp_online_close(self):
        online, self.mp_online = self.mp_online, None
        self.mp_online_sent = self.mp_online_flow_sent = self.publish_sent = None
        if online is not None:
            online.close()

    def op_online_shown(self, shown):
        """The Online games page is in front (and the window not minimised): the list is read while it is."""
        service = self.mp_online_service()
        service.shown = self.mp_online_shown_now = bool(shown)
        self.mp_online_sent = None
        return {}

    def op_online_retry(self):
        self.mp_online_service().reader.retry()
        return {}

    def op_online_ask(self, room, role):
        view = self.mp_online_service().reader.view
        found = next((item for item in (view.rooms if view is not None else ()) if item.room == room), None)
        if found is None or role not in ('play', 'watch'):
            return {'gone': True}
        self.mp_online.ask(found, role)
        return {}

    def op_online_cancel(self):
        if self.mp_online is not None and self.mp_online.flow is not None:
            self.mp_online.flow.cancel()
        return {}

    def mp_online_owned(self) -> set:
        owned = set()
        with self.mp_lock:
            games = list(self.mp_games)
        for _entry, game in games:
            machine, rom = getattr(game, 'machine', None), getattr(game, 'rom', None)
            if isinstance(machine, str) and isinstance(rom, bytes):
                owned.add((machine, rom.hex()))
        return owned

    def mp_online_tick(self):
        service = self.mp_online
        if service is None:
            return
        if service.shown:
            reader, owned = service.reader, self.mp_online_owned()
            view = reader.view
            rooms = list(view.rooms) if view is not None else []
            key = (id(view), reader.closed, reader.stopped, reader.last, tuple(sorted(service.pings.items(), key=str)),
                   len(owned))
            if key != self.mp_online_sent:
                self.mp_online_sent = key
                self.channel.event('online_list', rooms=[{
                    'room': room.room, 'system': room.system, 'game': room.game, 'seats': room.seats_total,
                    'taken': room.seats_total - room.seats_free, 'mode': room.mode, 'host': room.host,
                    'state': room.state, 'public': bool(room.public), 'ping': service.pings.get(room.room),
                    'watching': room.watching or 0, 'spectators': room.spectators or 0, 'age': room.age,
                    # « Watch » is not offered from the list: a guest takes no match in progress from a room it did not
                    # choose (lan_late's gate), so it would end in a refusal
                    'play': bool(room.offers('play')), 'watch': services.LIST_WATCHING and bool(room.offers('watch')),
                    'mine': (room.system, room.identity) in owned} for room in rooms],
                    loaded=view is not None, closed=bool(reader.closed), stopped=bool(reader.stopped), last=reader.last or '',
                    newer=bool(view is not None and view.newer), paused=bool(view is not None and view.paused),
                    stale=bool(view is not None and view.stale))
            self.mp_online_measure()
        flow = service.flow
        state = None if flow is None else (flow.state, flow.reason, flow.last)
        if state != self.mp_online_flow_sent:
            self.mp_online_flow_sent = state
            self.channel.event('online_flow', state=flow.state if flow else '', reason=flow.reason or '' if flow else '',
                               last=flow.last or '' if flow else '', host=getattr(getattr(flow, 'target', None), 'host', '')
                               if flow else '')
            if flow is not None and flow.state == 'accepted' and flow.invitation is not None:
                key = services.accepted_key(flow)
                self.mp_accepted(key, flow.passcode)
                self.channel.event('online_accepted', key=key)
        for ask in service.take_asks():
            self.mp_online_heard(ask)
        self.publish_draw()

    def mp_online_measure(self):
        """A Public room's ping, while the page is shown: one probe per address, at most PINGS_AT_ONCE a round, a round at the
        list's own `refresh` (review S5); the figures of rooms no longer listed are dropped."""
        service = self.mp_online
        view = service.reader.view if service is not None else None
        now = time.monotonic()
        if view is None or self.mp_online_pinging or now - self.mp_online_ping_at < view.refresh:
            return
        listed = {room.room for room in view.rooms}
        for room in [key for key in service.pings if key not in listed]:
            service.pings.pop(room, None)
        targets = {}
        for room in view.rooms:
            if room.public and room.address:
                targets.setdefault(room.address, []).append(room.room)
        if not targets:
            return
        self.mp_online_pinging, self.mp_online_ping_at = True, now
        order = list(targets.items())
        start = self.mp_online_ping_round % len(order)
        self.mp_online_ping_round += 1
        round_targets = (order[start:] + order[:start])[:services.PINGS_AT_ONCE]
        pings = service.pings

        def work():
            try:
                for address, rooms in round_targets:
                    if not service.shown:
                        break
                    figure = services.measure_ping(address)
                    for room in rooms:
                        pings[room] = figure
            finally:
                self.mp_online_pinging = False
        threading.Thread(target=work, name='online-ping', daemon=True).start()

    # --- the host's published room -----------------------------------------------------------------------------------
    def mp_online_blocked(self):
        # `online_blocked` since the list exists; the first beta of 1.15.0 wrote under the other name
        saved = [tags for tags in (self.saved.get('online_blocked'), self.saved.get('mp_online_blocked')) if isinstance(tags, list)]
        return services.blocked_tags(dict.fromkeys(tag for tags in saved for tag in tags if isinstance(tag, str)))

    def mp_online_block(self, tag):
        blocked = services.with_blocked(self.mp_online_blocked(), tag)
        if blocked is not None:
            self.set_preferences({'online_blocked': list(blocked)})
            self.mp_call('block', tag)

    def mp_online_pending(self) -> int:
        """Watch asks answered yes in the last PENDING_WATCH seconds whose member has not arrived (review N8)."""
        now = time.monotonic()
        recent = tuple(when for when in self.mp_online_pending_watch if now - when < services.PENDING_WATCH)
        self.mp_online_pending_watch = recent
        model = self.mp_model()
        arrived = len(getattr(model, 'listed', {}) or {}) if model is not None else 0
        return max(0, len(recent) - arrived)

    def publish_copy(self, model) -> bool:
        """The card's choices copied for the listing's thread (`publish_snapshot`); True when the room is to be listed."""
        from .netplay import late_join, seat_map
        choices = self.publish_choices
        on = bool(choices['on']) and services.publish_reason(self.mp_role == 'host', model, choices['public']) is None
        late = False
        if model is not None:
            with model.lock:
                machine, sharing = (model.game or {}).get('machine'), model.sharing
            late = late_join.offers_late_join(machine, seat_map.BY_NAME.get(sharing, seat_map.LINK))
        self.publish_snapshot = {'on': on, 'public': choices['public'], 'watch': choices['watch'], 'ping': choices['ping'],
                                 'late': late, 'blocked': self.mp_online_blocked(), 'pending': self.mp_online_pending()}
        return on

    def publish_describe(self):
        model = self.mp_model()
        if model is None or self.mp_closing.is_set():
            return None
        return services.publish_fields(model, self.publish_snapshot)

    def op_publish(self, on=False, public=False, watch=True, ping=''):
        """The card: published or not, On request or Public, the spectators, the max ping. Told to the room and the list."""
        self.publish_choices = {'on': bool(on), 'public': bool(public), 'watch': bool(watch), 'ping': services.ping_ms(ping)}
        model = self.mp_model()
        on = self.publish_copy(model)
        controller = self.mp_controller
        worker = getattr(controller, 'worker', None)
        if worker is not None and self.mp_role == 'host':
            worker.call('online_probes', on=on and self.publish_choices['public'])
            worker.call('online_max_ping', ms=self.publish_choices['ping'] if on else None)
        if on:
            self.mp_online_service().publish(self.publish_describe)
        elif self.mp_online is not None:
            self.mp_online.unpublish()
        self.publish_draw(force=True)
        return {}

    def publish_left(self):
        """The room closed: withdrawn, and the next room starts unpublished."""
        self.publish_choices = {**self.publish_choices, 'on': False}
        if self.mp_online is not None:
            self.mp_online.unpublish()

    def publish_state(self, model) -> dict:
        """What the card shows: why it cannot be published, or how the listing goes (the listing's state and code)."""
        reason = services.publish_reason(self.mp_role == 'host', model, self.publish_choices['public'])
        listing = self.mp_online.listing if self.mp_online is not None else None
        return {'reason': reason or '', 'state': getattr(listing, 'state', '') or '' if listing else '',
                'code': str(getattr(listing, 'last', '') or '') if listing else '',
                'listed': bool(self.publish_choices['on'] and listing is not None and listing.room)}

    def publish_draw(self, force=False):
        model = self.mp_model()
        if self.mp_role != 'host' or model is None or not model.internet:
            return
        on = self.publish_copy(model)       # a room that stopped being reachable, a late join now offered...
        if on and (self.mp_online is None or self.mp_online.listing is None):
            self.mp_online_service().publish(self.publish_describe)   # signed in again with the box still ticked (F11)
        state = self.publish_state(model)
        if force or state != self.publish_sent:
            self.publish_sent = state
            self.channel.event('mp_publish', **state)

    def mp_online_heard(self, ask):
        """An ask for this PC's published room: a blocked account is refused without a question; a watch ask in Public is
        answered alone while a watch slot is free; a play ask is put to the player (`online_question`)."""
        listing = self.mp_online.listing if self.mp_online is not None else None
        controller = self.mp_controller
        if listing is None or listing.room is None or controller is None:
            return
        if ask.tag in self.mp_online_blocked():
            services.answer_ask(listing, controller, ask, False, False, '')
            return
        if ask.role == 'watch':
            self.publish_copy(controller.model)
            fields = self.publish_describe()
            accept = bool(fields) and fields.get('kind') == 'public' and fields.get('watching', 0) < fields.get('spectators', 0)
            self.mp_online_answer_ask(listing, controller, ask, accept, True)
            return
        self.nearby_questions += 1
        self.mp_online_asks[self.nearby_questions] = ask
        self.channel.event('online_question', call=self.nearby_questions, name=self.mp_online_name(ask.name))

    def mp_online_name(self, name):
        from .netplay import online_list
        return '' if name == online_list.UNNAMED else name

    def mp_online_answer_ask(self, listing, controller, ask, accept, auto):
        name = self.mp_online_name(ask.name) or self.tr('mp_online_unnamed')
        if services.answer_ask(listing, controller, ask, accept, auto, name) and ask.role == 'watch':
            self.mp_online_pending_watch = tuple(self.mp_online_pending_watch) + (time.monotonic(),)

    def op_online_answer(self, call, choice):
        """The player's answer to « Lucas asks to play »: accept, refuse, or block (refuse that account from now on)."""
        ask = self.mp_online_asks.pop(call, None)
        listing = self.mp_online.listing if self.mp_online is not None else None
        controller = self.mp_controller
        if ask is None or listing is None or listing.room is None or controller is None:
            return {}
        if choice == 'block':
            self.mp_online_block(ask.tag)
        self.mp_online_answer_ask(listing, controller, ask, choice == 'accept', False)
        return {}

    def op_online_block(self, guest):
        """The host blocks the account of a member let in from the online list."""
        model = self.mp_model()
        tag = (dict(getattr(model, 'listed', {}) or {}) if model is not None else {}).get(guest)
        if tag:
            self.mp_online_block(tag)
        return {}

    def multiplayer_signing_out(self):
        """Before the account's token goes: the room published on the online list is withdrawn with it (2 s at most)."""
        if self.mp_online is not None:
            self.mp_online.sign_out()
