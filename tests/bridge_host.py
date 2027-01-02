"""A Bridge without its window, its thread or its set-up: the tests give it only what the method under test reads."""
from __future__ import annotations

import re
import threading
from unittest.mock import Mock

from retrorecomp import ui_bridge


def bridge(**attributes):
    """A bare bridge in English: `log` lines in `.lines`, events in `.channel` (a Mock), preferences in `.saved`."""
    host = ui_bridge.Bridge.__new__(ui_bridge.Bridge)
    host.language, host.saved, host.lines, host.channel = 'en', {}, [], Mock()
    host.items = {}                 # the queue: empty before its first scan, as a real one
    host.log = host.lines.append
    host.games_cancel = threading.Event()               # Compiled Games' Stop, which a close sets too
    host.set_preferences = lambda values: host.saved.update(values)
    host.queue_changed, host.queue_saver = host.save_queue, Mock()      # written at once: no timer outlives the test's folder
    for name, value in attributes.items():
        setattr(host, name, value)
    return host


def events(host, name):
    return [call.kwargs for call in host.channel.event.call_args_list if call.args == (name,)]


def timeless(lines):
    """Lines of the log without the time each job took."""
    return [re.sub(r'\(\d+\.\d s\)', '(time)', line) for line in lines]
