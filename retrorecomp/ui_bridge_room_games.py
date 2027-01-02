"""The picked game of a multiplayer room, as it changes on this PC while the room is open (ui_bridge_multiplayer.py's thread steps it).

However the game was converted again (the room's own button, Compiled Games, Convert, another core), added, moved, renamed or deleted, its
copies in the collection change: a guest's answer to the pick is then read again and sent when it is another one, and a host's pick is made
again when the game is no longer the one it sent. A change is taken once it has held for two looks (the executable and its report are
published one after the other), so within about a second, and kept for later while this PC plays the match or converts that game: a
converter writes a first report without the game's identity, and a finished one before the new executable is in place.

A host's pick whose files are gone, or that cannot be picked as it is now, is taken back, and made again when it can be (`mp_lost`).

While it converts, the others read so in the chat (CONVERTING, then READY or FAILED, once each, in English): the lobby has no state for it, and a
chat line is understood by a room of any version.

Also here: whether the picked game is in the conversion line, and who has to do what when a guest's copy is not the host's (`mend`)."""
from __future__ import annotations

import time
from pathlib import Path

from . import __version__

LOOK_EVERY = 0.5
AWAY_LOOKS = 4                  # looks in a row without the picked copy's executable before it is gone: a drive may blink
CONVERTING, READY, FAILED = 'Converting this game again…', 'Ready with the new version.', 'The conversion failed.'
STILL_OTHER = "Still another version than the host's."


def _file(path) -> tuple | None:
    try:
        found = Path(path).stat() if path else None
    except (OSError, ValueError):
        return None
    return (found.st_mtime_ns, found.st_size) if found is not None else None


def copies(rows, machine: str, rom: str) -> list:
    """The collection's rows of that game (lobby_check.LocalLibrary's own rule)."""
    from .netplay.lobby_check import LocalLibrary
    return [row for row in rows if LocalLibrary._of(row, machine, rom)]


def signature(rows) -> tuple:
    """What changes when one of these copies does: which they are, and the size and date of each executable and report."""
    return tuple(sorted((str(row.executable), str(row.report or ''), _file(row.executable) or (), _file(row.report) or ()) for row in rows))


def mend(answer, game, here=None) -> str:
    """Who makes a guest's copy the host's version again: 'me' (converted again, it can be), 'host' (the host's is the earlier one), 'update'
    (the host's comes from a later Retro-Recomp than this one), '' when none of them would do it, or nothing is wrong. `answer`: the
    guest's own record (lobby_client.answers), `game`: the pick."""
    from .machine_cores import cores, identity_label, offered, option_names
    from .netplay import control, lobby_check
    if not answer or answer.get('entry') is None or answer.get('status') not in (control.CHECK_OTHER, control.CHECK_REBUILT):
        return ''
    here = here or lobby_check.parse_version(__version__) or (0, 0, 0)
    mine, theirs = tuple(answer.get('version') or (0, 0, 0)), tuple((game or {}).get('converter') or (0, 0, 0))
    reasons = answer.get('reasons') or 0
    if reasons & lobby_check.R_FIRMWARE and not reasons & lobby_check.R_CONVERTER:
        return ''                           # the same BIOS first: said by the check itself
    for name, _, there in answer.get('differs') or ():
        if name == 'standard' or identity_label(name) is not None:
            continue
        machine = (game or {}).get('machine')
        if name not in option_names() or (there or cores(machine)[0].id) not in {core.id for core in offered(machine)}:
            return ''                       # an option this PC cannot give it from here: named by the check
    if theirs > here:
        return 'update'
    return 'host' if theirs < mine and mine >= here else 'me'


def core_wanted(answer, game) -> str | None:
    """The core that makes this PC's copy the host's, when the two differ in it (None: leave it)."""
    from .machine_cores import option_name, primary
    machine = (game or {}).get('machine')
    for name, _, there in (answer or {}).get('differs') or ():
        if machine and name == option_name(machine):
            return there or primary(machine).id
    return None


class RoomGames:
    """Mixin of MultiplayerServices."""

    mp_look_at = 0.0
    mp_copies = None                # [what was picked, the copies read for it (None: not yet), the copies at the last look]
    mp_game_state = ''              # the picked game in the line: 'waiting', 'running' or ''
    mp_idle_looks = 0               # looks in a row without the reconversion the room asked for
    mp_told = None                  # the pick whose conversion the chat was told of, until its end is told too
    mp_outcome = None               # how that conversion ended (True: a game was made), None while it runs
    mp_gone_looks = 0               # looks in a row without it in the line, its end unheard of (stopped)
    mp_away_looks = 0               # looks in a row without the executable the host picked
    mp_lost = None                  # (machine, ROM) of the host's pick that was taken back here: picked again when it can be

    def mp_forget_games(self):
        """A room is left, or another begins: what was followed in it is over."""
        self.mp_copies, self.mp_game_state, self.mp_told, self.mp_outcome, self.mp_lost = None, '', None, None, None
        self.mp_gone_looks = self.mp_away_looks = self.mp_idle_looks = 0

    def mp_converting_now(self, machine, rom) -> bool:
        """That game is being converted here: its report and its executable are not yet, or no longer, each other's."""
        return self.mp_in_line(machine, rom) == 'running'

    def mp_in_line(self, machine, identity) -> str:
        """That game in the conversion line: 'running', 'waiting' (its ROM being looked for included) or ''."""
        line = getattr(self, 'line', None)
        state = line.state_of(('id', machine, identity)) if line is not None else ''
        if state:
            return state
        pairs = list((getattr(self, 'lookup', None) or {}).get('pairs') or ())
        for chosen, *_ in getattr(self, 'deferred_reconversions', None) or ():
            pairs.extend(chosen)
        return 'waiting' if any((game.system, game.identity) == (machine, identity) for game, _ in pairs) else ''

    def mp_conversion_ended(self, machine, identity, status):
        """A conversion of the line ended (ui_bridge.Messages, from its threads): the one the chat was told of, or another."""
        if self.mp_told == (machine, identity):
            self.mp_outcome = status in ('success', 'current', 'existing')

    def mp_tell_conversion(self, picked, state, settled):
        """The chat's lines about the picked game's conversion. `settled`: the room has the copies as they are now."""
        if self.mp_told is not None and self.mp_told != picked[:2]:
            self.mp_told = None                             # another game is picked: nobody waits for that one
        if state == 'running':
            self.mp_gone_looks = 0
            if self.mp_told is None:
                self.mp_told, self.mp_outcome = picked[:2], None
                self.mp_call('say', CONVERTING)
            return
        if self.mp_told is None or state:
            return
        self.mp_gone_looks += 1
        if self.mp_outcome is None and self.mp_gone_looks < 4:
            return                                          # its end is on its way here
        if not self.mp_outcome:
            self.mp_told = None
            self.mp_call('say', FAILED)
        elif settled:
            from .netplay import control
            self.mp_told = None
            same = self.mp_role == 'host' or (self.mp_own_answer() or {}).get('status') == control.CHECK_SAME
            self.mp_call('say', READY if same else STILL_OTHER)

    def mp_watch_reconvert(self):
        """The reconversions asked from the room. Over once the game's report was written again and it left the line, or once nothing holds
        it any more (stopped, failed, its ROM not found). The picked game itself is followed by mp_watch_games; one of an
        earlier version, which could not be picked, is no longer « to reconvert » and is picked here."""
        from . import multiplayer_services as services
        waiting = self.mp_reconverting
        if waiting is not None and not self.mp_in_line(waiting[2].system, waiting[2].identity):
            written = services.stamp_now(waiting[0]) not in (None, waiting[1])
            self.mp_idle_looks = 0 if getattr(self, 'looking_up', False) else self.mp_idle_looks + 1
            if written or self.mp_idle_looks > 1:
                self.mp_reconverting, self.mp_idle_looks, self.mp_version = None, 0, -1
                self.channel.event('mp_reconverted', key=waiting[2].key)
        stale = self.mp_stale_wait
        if stale is not None and not self.mp_in_line(stale[2].system, stale[2].identity) and services.stamp_now(stale[0]) not in (None, stale[1]):
            self.mp_stale_wait = None
            with self.mp_lock:
                self.mp_stale.discard(stale[2].executable)
            if self.mp_role == 'host' and self.mp_controller is not None:
                self.op_mp_pick(stale[2].key)
            self.channel.event('mp_reconverted', key=stale[2].key, stale=True)

    def mp_watch_games(self):
        """One look at the picked game's copies on this PC (every LOOK_EVERY)."""
        now = time.monotonic()
        if now < self.mp_look_at:
            return
        self.mp_look_at = now + LOOK_EVERY
        self.mp_watch_reconvert()
        controller = self.mp_controller
        if controller is None:
            self.mp_copies, self.mp_game_state = None, ''
            return
        model, host = controller.model, self.mp_role == 'host'
        with model.lock:
            game, selection, phase, me = model.game, model.selection, model.phase, model.me
            playing = phase != 'lobby' and (host or any(row.get('guest') == me and row.get('in_match') for row in model.players))
        if not isinstance(game, dict):
            self.mp_game_state = ''
            if host and self.mp_lost is not None:
                self.mp_look_for_lost(controller)
            else:
                self.mp_copies = None
            return
        state = self.mp_in_line(game['machine'], game['rom'])
        if state != self.mp_game_state:
            self.mp_game_state, self.mp_version = state, -1         # the room is drawn again
        rows = copies(self.compiled_inventory.snapshot(), game['machine'], game['rom'])
        seen, picked = signature(rows), (game['machine'], game['rom'], None if host else selection)
        fresh = self.mp_copies is None or self.mp_copies[0] != picked
        if not playing and (not host or len(model.players) > 1):
            self.mp_tell_conversion(picked, state, not fresh and seen == self.mp_copies[1])
        if fresh:
            self.mp_copies = [picked, None, seen]           # read once more: it may have changed since the pick was answered
            return
        known, self.mp_copies[2] = self.mp_copies[2], seen
        if seen == self.mp_copies[1]:
            self.mp_away_looks = 0
        if seen != known or seen == self.mp_copies[1] or playing or state == 'running':
            return
        if host and not self.mp_pick_follows(controller, rows, picked[:2]):
            return                                          # its files are not both there: looked at again
        self.mp_copies[1] = seen
        if not host:
            controller.recheck(quiet=True)
            self.mp_version = -1

    def mp_pick_follows(self, controller, rows, game) -> bool:
        """The host's pick as its copy is now: the same executable, else the newest copy of the same `game` (machine, ROM) once the picked one
        is really away. False: looked at again (its files are not both there, or the room has not echoed a newer pick yet)."""
        from . import multiplayer_services as services
        entry = controller.picked
        if entry is None:
            return True
        if not copies([entry], *game):
            return False
        own = next((row for row in rows if row.key == entry.key), None)
        found = own if own is not None and _file(own.executable) else None
        if found is None:
            found = max((row for row in rows if _file(row.executable)), key=lambda row: row.modified, default=None)
            self.mp_away_looks += 1
            if (own is not None or found is None) and self.mp_away_looks < AWAY_LOOKS:
                return False
        self.mp_away_looks = 0
        if found is None:
            controller.clear_pick()
            self.mp_lost = game
            self.channel.event('mp_picked', key=entry.key, again=True, refused=True, gone=True)
            return True
        outcome = controller.repick(found)
        if outcome == 'refused':
            self.mp_lost = game
        if outcome in ('sent', 'refused'):
            self.channel.event('mp_picked', key=found.key, again=True, refused=outcome == 'refused',
                               **({'forced': services.forced_standard(found)} if outcome == 'sent' else {}))
        return outcome != 'unreadable'

    def mp_look_for_lost(self, controller):
        """The room has no game since the host's was taken back: picked again once a copy of it is there and can be, each change tried once."""
        from . import multiplayer_services as services
        rows = copies(self.compiled_inventory.snapshot(), *self.mp_lost)
        seen, key = signature(rows), ('lost', *self.mp_lost)
        if self.mp_copies is None or self.mp_copies[0] != key:
            self.mp_copies = [key, None, seen]
            return
        known, self.mp_copies[2] = self.mp_copies[2], seen
        if seen != known or seen == self.mp_copies[1] or self.mp_converting_now(*self.mp_lost):
            return
        self.mp_copies[1] = seen
        found = max((row for row in rows if _file(row.executable)), key=lambda row: row.modified, default=None)
        if found is not None and not controller.pick(found):
            self.mp_lost = None
            self.channel.event('mp_picked', key=found.key, again=True, refused=False, forced=services.forced_standard(found))
