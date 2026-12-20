"""A match that runs takes a player or a spectator (session ABI 11): the part of the lockstep driver that lets them in.

Star only. The host's **vacant** seats (`Settings.vacant`) have nobody on
them: the host writes a neutral record for each beside its own, relayed like any other, so nobody ever waits for them, and they
are not peers. `let_in(seat, token)` asks the host's game for its state before the next frame F it can vouch for (EXPORT; one at
a time, `EXPORTS_PER_MINUTE`), adds the seat as a **joining** peer whose records it relays from F - 1, and gives the image to
`on_join` (the room carries it). The newcomer's driver (`Settings.start_frame`) hands its game the image (STATE_IN, SETUP_LATE),
takes the seat's neutral records from the host, and runs F onwards **silently** as their records come. Once its game is near the
host's frame, the host names the newcomer's first own record K (JOIN) and stops writing the seat at K; the newcomer runs from
K - delay live, and its record K, made by the LOCAL of that frame, ends the join on the host. A join that does not end within
`JOIN_WITHIN`, a newcomer that goes silent or stalls the match, or a game that cannot export, drops the join: the seat is
vacant again and the match goes on. A **spectator** (`let_watch`, `Settings.watch`) is let in the same way under a peer id
above the seats (`MAX_WATCHERS`): it has no record, the host relays every seat's records to it and never waits for it, ignores
its digests (a spectator out of step stops watching alone), and a spectator that goes silent or leaves is only removed; it
catches up silently to the host's last word, then watches live. The host refuses its own F9 (a load of the match's state) when
a player let in since its last F8 has no such state.

`LockstepDriver` takes this mixin; its state (`_vacant`, `_joining`, `_export`, `_catch_up`, `_own_from`...) is set up in the
driver's `__init__`, and the frames of a player catching up are given by the driver's `_step`. It opens nothing: the image
travels through `on_join`, which the room carries.
"""
from __future__ import annotations

import time

from . import input_records as wire
from . import seat_map
from . import session_pipe as pipe

DROP_BYES = 3           # the BYE to a dropped newcomer, sent as many times as lockstep.BYE_COPIES

HOST = seat_map.HOST                # the host's seat
JOIN_WITHIN = 30.0           # a player let in whose first own record has not come by then is dropped (the lead's condition 2)
EXPORT_WITHIN = 10.0         # the host's game hands over its state within this
EXPORT_RETRIES = 30          # frames an export the game refused is asked again at, before the join is dropped
EXPORTS_PER_MINUTE = 4       # states a room's host exports in a minute, at most (one in flight at a time)
JOIN_NEAR = 8                # frames: the host names the newcomer's first record once its game is this close (plus the delay)
JOIN_MARGIN = 6              # frames of the seat's neutral records the host writes after naming it (the newcomer's last catch-up)
MAX_WATCHERS = wire.MAX_WATCHERS     # spectators of a match, at most (peer ids from the seats on)
# The machines whose late-join proof passed (step 4: tools/session_late_join_selftest.py, a state exported in one process and
# loaded in another ends on equal digests, and damaged images are refused). Only they offer « Keep seats open »; empty until
# then. A test names its own (`test_settings`).
# Measured 6 Dec 2026 (.build/next-version/ABI11-late-join.md, « Step 4 results »): every one passed both tiers with a newcomer and a
# spectator, and refused the six damaged images. The NES, the Mega Drive and the Atari ST joined once their loaders were fixed (the
# three lines under the list).
# The machines whose restart in a match goes back to a snapshot of their own first frame (the Atari ST's rr_st_snapshot_restart,
# the Amiga's a_boot, the GBA's g_boot_state): a member let in late took it after the image it loaded, so after a late join the
# host's restart relaunches the match for everyone instead (the lead's option 3, 6 Dec 2026). The others reset their hardware.
RESTART_FROM_BOOT: frozenset = frozenset({'atarist', 'amiga', 'gba'})
# 20 Dec 2026: the Amiga left the list (both ends: nothing is offered that a guest refuses) until its loader checks a whole image.
PROVEN_MACHINES: frozenset = frozenset({'sms', 'gg', 'gb', 'pce', 'snes', 'msx', 'msx2', 'msx2plus', 'ng', 'cps1', 'cps2', 'nes', 'md', 'atarist'})   # nes: spec/nes-late-join (Contra, both tiers, a snapshot that loads in another process)
# md: spec/md-late-image (Streets of Rage 2, delay and rollback 4, 6/6 damaged refused; image 206,932 bytes, its quick state's portable form)
# atarist: spec/atarist-late-join (Bomb Jack, both tiers; the snapshot carries no host address)
# The largest state image a room hands over (with the kit's header): the largest measured on a proven machine plus a quarter,
# rounded up to a MiB, never above the kit's own bound (step 4 writes the table in .build/next-version/ABI11-late-join.md).
# Until then the kit's bound. A game whose snapshot bound passes it never starts a join (`_join_refusal`).
MAX_IMAGE = 9 * 1024 * 1024     # the Amiga's bound (7 127 030 B, the largest proven) plus a quarter, rounded up to a MiB
JOIN_REPEAT = 0.05           # the JOIN is said again this often until the newcomer's first record comes


def offers_late_join(machine: str | None, sharing: int, proven=None) -> bool:
    """Whether a match of `machine` in this input mode may keep seats open: a proven machine, never a link-cable match."""
    return bool(machine) and machine in (PROVEN_MACHINES if proven is None else proven) and sharing != seat_map.LINK


class LateJoin:
    def cancel_join(self, seat: int, why: str) -> None:
        """The host: a join or a spectator the room cannot carry on (the member's game did not start): dropped, the match goes on."""
        def cancel():
            if seat in self._joining:
                self._drop_join(seat, why)
            elif seat in self._watchers:
                self._watcher_gone(seat, why)
        self._events.put(('call', cancel))

    def let_in(self, seat: int, token: int) -> None:
        """The host: a player takes vacant `seat` while the match runs. `on_join` hears what follows: 'exported' with the image
        to carry to that player's worker, then 'joined' or 'dropped'; or 'refused' with the reason."""
        self._events.put(('call', lambda: self._let_in(seat, token)))

    def let_watch(self, watcher: int, token: int) -> None:
        """The host: a spectator (peer id `watcher`, from `seats` to `seats + MAX_WATCHERS - 1`) watches the match that runs.
        `on_join` hears 'exported', then 'watching' (or 'dropped'), and 'left' when it goes; or 'refused'."""
        self._events.put(('call', lambda: self._let_in(watcher, token, watch=True)))

    def _seat_peers(self) -> list[int]:
        """The peers that hold a seat (not the spectators)."""
        return [peer for peer in self.peers if peer < self.seats]

    def _neutral(self) -> tuple:
        """A record with nothing pressed, of the shape this match's records have (what a vacant seat holds)."""
        if self.pointer:
            return (0, 0, pipe.NO_AXES if self.sticks else None, pipe.NO_KEYS if self.keyboard else None, pipe.NO_POINTER)
        if self.keyboard:
            return (0, 0, pipe.NO_AXES if self.sticks else None, pipe.NO_KEYS)
        return (0, 0, pipe.NO_AXES) if self.sticks else (0, 0)

    def _fill_vacant(self):
        """The host: every vacant seat holds a neutral record wherever the host holds its own, up to the first record of a
        player being let in there."""
        mine = len(self._records[self.seat])
        for seat in sorted(self._vacant):
            log, stop = self._records[seat], self._joining.get(seat, {}).get('record')
            while len(log) < mine and (stop is None or len(log) < stop):
                log.append(self._neutral())


    def _join_tell(self, seat: int, event: str, info: dict) -> None:
        if self.on_join is not None:
            self.on_join(seat, event, info)

    def _export_point(self) -> tuple | None:
        """(F, the seat mapper's state before F): the frame whose state the host's game can hand over now, all of its past
        confirmed. The delay tier: the next frame to run (the game holds the state before it). None: not now."""
        return self.next_run, self._seat_state

    def _join_refusal(self, seat: int, now: float, watch: bool = False) -> str | None:
        hello = self.hello
        if self.seat != HOST or not self.star:
            return 'only the host of a star lets a player in'
        if not self.settings.late_join:
            return 'this machine does not take a player in a match that runs'
        if hello is None or not (hello.caps & pipe.CAP_SNAPSHOT and hello.snap_bound > 0):
            return 'this game keeps no state to hand over'
        if hello.image_size + pipe.STATE_HEADER + 255 > MAX_IMAGE:     # the header and the longest machine name
            return "this game's state is too large to hand over"
        if self.settings.sharing == seat_map.LINK:
            return 'a link cable match takes no player while it runs'
        if self._phase != 'play' or self._holding or self.outcome is not None or self.next_run < 1:
            return 'the match is not running'
        if self.paused is not None:
            return 'the match is paused'
        if watch:
            if not self.seats <= seat < self.seats + MAX_WATCHERS or seat in self.peers:
                return 'no room for this spectator'
        elif seat not in self._vacant or seat in self._joining:
            return 'this seat is not free'
        if self._export is not None:
            return 'another player is being let in'
        if len(self._exports) == EXPORTS_PER_MINUTE and now - self._exports[0] < 60.0:
            return 'too many players let in this minute'
        return None

    def _let_in(self, seat: int, token: int, watch: bool = False) -> None:
        now = time.monotonic()
        reason = self._join_refusal(seat, now, watch)
        point = self._export_point() if reason is None else None
        if reason is None and point is None:
            reason = 'no state to hand over yet'
        if reason is not None:
            self.stats['joins_refused'] += 1
            self._join_tell(seat, 'refused', {'reason': reason})
            return
        first, state = point
        self._exports.append(now)
        self._late_seen = True                  # a restart from now on relaunches (review S3): the newcomer's boot differs
        self._export = {'seat': seat, 'frame': first, 'token': token & 0xffffffffffffffff, 'parts': bytearray(), 'total': 0,
                        'since': now, 'seat_state': (state.sharing, state.token, list(state.previous))}
        self._add_peer(seat, first, now)
        self._joining[seat] = {'first': first, 'record': None, 'since': now, 'told': 0.0, 'watch': watch}
        self._tell(pipe.export(first, token))

    def _state_out(self, payload: bytes) -> None:
        """A part of the state this game hands over; the whole image, checked, goes to `on_join`."""
        export = self._export
        if export is None:
            self.stats['packets_ignored'] += 1
            return
        try:
            total, offset, data = pipe.parse_state_out(payload)
        except ValueError as error:
            self._drop_join(export['seat'], str(error))
            return
        if export['total'] == 0:
            export['total'] = total
        if total != export['total'] or offset != len(export['parts']):
            self._drop_join(export['seat'], 'a state image out of order')
            return
        export['parts'] += data
        if len(export['parts']) < total:
            return
        image = bytes(export['parts'])
        header = pipe.state_header(image)
        if (header is None or header['abi'] != pipe.ABI or header['frame'] != export['frame']
                or header['token'] != export['token']):
            self._drop_join(export['seat'], 'the state image is not the one asked for')
            return
        self._export = None
        self._join_tell(export['seat'], 'exported', {
            'frame': export['frame'], 'image': image, 'token': export['token'], 'delay': self.delay,
            'seat_state': export['seat_state'], 'machine': header['name']})

    def _name_record(self, seat: int, sender_frame: int) -> None:
        """The host names a joining player's first record K once its game, past the image's frame, is near the host's: the
        seat's neutral records stop at K."""
        info = self._joining[seat]
        if info['record'] is not None or (self._export is not None and self._export['seat'] == seat):
            return
        if sender_frame < info['first'] or sender_frame + JOIN_NEAR + self.delay < self.next_run:
            return
        if info.get('watch'):                   # a spectator near the match watches: no record to name
            del self._joining[seat]
            self._watchers.add(seat)
            self._late_seen = True
            self._join_tell(seat, 'watching', {'first': info['first']})
            return
        info['record'] = len(self._records[seat]) + JOIN_MARGIN
        info['told'] = 0.0
        self._say_join(seat, time.monotonic())

    def _say_join(self, seat: int, now: float) -> None:
        info = self._joining[seat]
        info['told'] = now
        self._send(seat, wire.encode_join(self.seat, seat, info['first'], info['record']))

    def _join_named(self, packet: wire.Packet) -> None:
        """The newcomer: the host's JOIN names its first own record (said again until it comes; the first one counts)."""
        if (not self._late_own or packet.who != self.seat or packet.first_frame != self.settings.start_frame
                or self._own_from is not None or packet.frame < len(self._records[self.seat])):
            self.stats['packets_ignored'] += 1
            return
        self._own_from = packet.frame
        if self._late_local is not None:
            pending, self._late_local = self._late_local, None
            self._local(*pending)

    def _join_done(self, seat: int) -> None:
        """The host: the newcomer's first own record came. Its seat is no longer vacant; it is a guest like the others."""
        info = self._joining.pop(seat)
        self._vacant.discard(seat)
        self._late_seen = True
        self._joined_floor = info['first'] if self._joined_floor is None else max(self._joined_floor, info['first'])
        self.stats['joins'] += 1
        self._join_tell(seat, 'joined', {'first': info['first'], 'record': info['record']})

    def _drop_join(self, seat: int, why: str) -> None:
        """The host: a join that cannot end. The seat is vacant again (its neutral records resume), the match goes on."""
        if self._export is not None and self._export['seat'] == seat:
            self._export = None
        info = self._joining.pop(seat, None)
        if seat in self.peers:                  # its game is told at once (review N3), not left to wait on a silent host
            for _copy in range(DROP_BYES):
                self._send(seat, wire.encode_bye(self.seat, wire.BYE_ENDED, 0))
        with self._admit:
            if seat in self.peers:
                self.peers.remove(seat)
        if info is not None:
            self.stats['joins_dropped'] += 1
        self._fill_vacant()
        self._join_tell(seat, 'dropped', {'reason': why})

    def _watcher_gone(self, seat: int, why: str) -> None:
        """The host: a spectator left, went silent or stopped watching (out of step): it is removed, nothing else changes."""
        with self._admit:
            if seat in self.peers:
                self.peers.remove(seat)
        self._watchers.discard(seat)
        self._join_tell(seat, 'left', {'reason': why})

    def _may_load(self) -> bool:
        """The host's F9: every player let in (or being let in) must have run the F8 it loads (one at or after the frame its
        game began from)."""
        floors = [info['first'] for info in self._joining.values() if not info.get('watch')]   # a spectator's game only stops
        if self._joined_floor is not None:
            floors.append(self._joined_floor)
        return not floors or (self._last_save is not None and self._last_save >= max(floors))

    def _export_refused(self) -> None:
        """The host's game could not hand over its state at that frame (a machine whose portable state is not ready at every
        frame end): asked again at the next frame it can vouch for, up to EXPORT_RETRIES times; then the join is dropped."""
        export = self._export
        export['tries'] = export.get('tries', 0) + 1
        self.stats['export_retries'] += 1           # counted (the room's log has the driver's stats at the match's end)
        if export['tries'] > EXPORT_RETRIES:
            self._drop_join(export['seat'], 'the game could not hand over its state')
        else:
            export['retry'] = True

    def _export_again(self) -> None:
        export = self._export
        point = self._export_point()
        if point is None or point[0] <= export['frame']:
            return                              # not a new frame yet
        first, state = point
        seat = export['seat']
        export.update(frame=first, parts=bytearray(), total=0, retry=False,
                      seat_state=(state.sharing, state.token, list(state.previous)))
        self._holds[seat] = [first - 2] * self.seats
        self._joining[seat]['first'] = first
        self._tell(pipe.export(first, export['token']))

    def _joins(self, now: float) -> None:
        """The host: the JOIN said again, an export asked again, and the limits of a join (`EXPORT_WITHIN`, `JOIN_WITHIN`).
        A pause stops a join's clocks (review S8): its records cannot come while nobody runs a frame."""
        last, self._joins_at = self._joins_at, now
        if self.paused is not None:
            if last is not None:
                for info in self._joining.values():
                    info['since'] += now - last
                if self._export is not None:
                    self._export['since'] += now - last
            return
        if self._export is not None and self._export.get('retry'):
            self._export_again()
        for seat, info in list(self._joining.items()):
            export = self._export
            if export is not None and export['seat'] == seat and now - export['since'] >= EXPORT_WITHIN:
                self._drop_join(seat, 'the game did not hand over its state in time')
            elif now - info['since'] >= JOIN_WITHIN:
                self._drop_join(seat, f'the player was not playing after {JOIN_WITHIN:g} s')
            elif info['record'] is not None and now - info['told'] >= JOIN_REPEAT:
                self._say_join(seat, now)
