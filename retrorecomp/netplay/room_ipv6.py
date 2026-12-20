"""The converter's side of a hosted room's IPv6: its address watched, the box opened for it and kept open, both undone with the room.

One thread (`start`), which talks to the model the window draws (`tell`) and to the room's worker (`move`). The address may change
during a long evening (the line came back, the operator gave another network): the room then listens on the new one and the
window says that the key changed. An address is believed gone or changed when two readings in a row say so.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from . import reach6

WATCH = 30.0                            # seconds between two readings of this PC's address
RETRY = 60.0                            # the box did not renew: asked again after this
STOP_WAIT = 10.0                        # seconds a room that closes waits for the box to take its rule back
RENEW_FLOOR = 60.0                      # never asked again sooner, whatever lease the box gives (a lease of a second is no reason)
PROBING, REFUSED = 'probing', 'refused'


class RoomIPv6:
    def __init__(self, tell: Callable, move: Callable, read: Callable, *, opening=None, renewing=None, closing=None,
                 clock=time.monotonic):
        """`tell(address, state)`: the model; `move(address or None)`: the worker; `read(current)`: this PC's `Address6` now, or None,
        `current` kept while it is still good."""
        self.tell, self.move, self.read, self.clock = tell, move, read, clock
        self.opening, self.renewing, self.closing = opening or reach6.open_hole, renewing or reach6.renew, closing or reach6.close_hole
        self._changed = threading.Condition()
        self._address: str | None = None        # what the room listens on, as its worker said
        self._left = False
        self._thread: threading.Thread | None = None

    def start(self, address: str | None, local_address: str, port: int) -> None:
        self._address, self.local_address, self.port = address, local_address, port
        self._thread = threading.Thread(target=self._run, name='room-ipv6', daemon=True)
        self._thread.start()

    def moved(self, address: str | None, refused: bool = False) -> None:
        """The worker's word: the room listens there now (None: over IPv4 alone; `refused`: it could not listen on the address it was
        sent, which this PC has)."""
        if refused:
            self.tell(None, REFUSED)
        with self._changed:
            self._address = address
            self._changed.notify_all()

    def stop(self, timeout: float = STOP_WAIT) -> None:
        """The room is over: waits (a moment) for the box's firewall to be put back."""
        with self._changed:
            self._left = True
            self._changed.notify_all()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        self._hole = None
        try:
            self._watch()
        except Exception as error:              # never ends a room: it goes on over IPv4
            from ..game_logs import unexpected
            unexpected('room ipv6', error)
        finally:
            self._undo()

    def _undo(self) -> None:
        hole, self._hole = self._hole, None
        if hole is not None:
            self.closing(hole)

    def _open(self, address: str) -> tuple[float, float | None]:
        """The box asked for that address; (when its lease ends, when to renew it or None)."""
        here = self.read(address)
        hole = self._hole = self.opening(address, self.port, self.local_address, getattr(here, 'gateway', ''), getattr(here, 'scope', 0))
        now = self.clock()
        self.tell(address, hole.state)
        return now + hole.lease, now + max(hole.lease / 2, RENEW_FLOOR) if hole.lease else None

    def _watch(self) -> None:
        opened_for, ends, again, seen = None, 0.0, None, None
        asked = None                            # the last address the worker was sent to: not again if it could not listen there
        while True:
            with self._changed:
                if self._left:
                    return
                address = self._address
            if address != opened_for:
                self._undo()
                opened_for, again, seen = address, None, None
                self.tell(address, PROBING if address else None)
                if address is not None:
                    ends, again = self._open(address)
            with self._changed:                 # closed, or moved while the box was asked: seen at once
                if not self._left and self._address == opened_for:
                    self._changed.wait(WATCH if again is None else max(0.0, min(WATCH, again - self.clock())))
                if self._left or self._address != opened_for:
                    continue
            now = self.clock()
            if again is not None and now >= again:
                granted = self.renewing(self._hole)
                if granted:
                    ends, again = now + granted, now + max(granted / 2, RENEW_FLOOR)
                    self.tell(address, reach6.OPENED)
                else:
                    again = now + RETRY
                    if now >= ends:
                        self.tell(address, reach6.NEEDED)
            here = self.read(address)
            here = here.address if here is not None else None
            if here == address:
                seen = asked = None
            elif here is not None and here == asked:
                continue
            elif seen == (here,):
                self.move(here)
                seen, asked = None, here
            else:
                seen = (here,)
