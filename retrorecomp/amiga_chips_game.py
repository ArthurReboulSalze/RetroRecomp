"""A game of the Amiga 500's second core, RR-Chips (machine_cores.py): what that core takes, and what its converter gives the machine's own
conversion so that the finished game runs on our chips (native/amiga_chips) in the place of vAmiga."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path


def refusal(path, variant: str = '') -> str:
    """Why this core cannot run a game, in words after « it », '' when it can (`Core.refusal`). An unreadable file is no refusal: its
    conversion says what is wrong with it."""
    path = Path(path)
    try:
        state = path.stat()
    except OSError:
        return ''
    return _refusal(str(path), variant, state.st_size, state.st_mtime_ns)


@lru_cache(maxsize=4096)
def _refusal(path: str, variant: str, _size: int, _changed: int) -> str:
    from .amiga import read_input
    from .amiga_chips import slave_of
    from .amiga_conversion import cd32_pad, is_floppy
    from .amiga_kickstart import request_of_slave
    try:
        source = read_input(path, variant)
        if is_floppy(source):
            return 'is on floppy disks'
        slave = slave_of(source)
        if request_of_slave(slave).mode:
            return 'needs a Kickstart'
    except Exception:       # the readers raise what they meet: the conversion that follows meets the same, and says it
        return ''
    return 'is played with a CD32 pad' if cd32_pad(source, slave) else ''
