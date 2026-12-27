"""An Internet room heard on another address of this PC: the part of the host's transport for a public address the host typed that is
this PC's own (its VPN's 100.x, December 2026). A mixin of `lan_transport.RoomHost`.

The room is bound to the address chosen for it, which its box's port leads to. A key that names another address of the PC led to a
port nobody listened on. The room now listens there too, on the same port number (a key names one), from when it is told until it
closes. Nothing it listened on is closed: who is in stays in, and what the box opened still leads to the room. Only an address
`invitation.check_bind_address` takes: a local range or a VPN's, never a public one, never all of them. No socket is made here.
"""
from __future__ import annotations

from . import invitation

ALSO_KEPT = 3                       # addresses typed one after the other: past this one more is refused


class HostAlso:
    """The host's side (a mixin of `lan_transport.RoomHost`)."""

    def _no_other_address(self) -> None:
        self._also: dict = {}       # the other addresses it listens on: address -> (tcp, udp)
        self._asked_also: list = []         # those asked for, for the room's own thread

    def listen_also(self, address: str) -> None:
        """The room listens on this address of the PC too, from its next turn on, and says `room_also`. ValueError for an address
        no room may be bound to; a Local room has its one address in its invitation, and ignores this."""
        wanted = invitation.check_bind_address(address, self.tests)
        with self._lock:
            if self.internet:
                self._asked_also.append(wanted)

    def _take_also(self) -> None:
        """On the room's thread, under its lock: the selector is not waiting."""
        asked, self._asked_also = self._asked_also, []
        for address in asked:
            self._emit({'event': 'room_also', 'address': address, 'refused': not self._open_also(address)})

    def _open_also(self, address: str) -> bool:
        if address == self.address or address in self._also:
            return True
        if len(self._also) >= ALSO_KEPT:
            return False
        try:
            self._also[address] = self._open_pair(address)
        except OSError as error:
            self.log.note(f'the room could not listen on {address} too: {error.strerror or type(error).__name__}')
            return False
        self.log.note(f'the room listens on {address} too')
        return True

    def _also_sockets(self) -> list:
        return [sock for pair in self._also.values() for sock in pair]
