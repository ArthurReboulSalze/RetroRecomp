"""What a scan reads of one file, read once (Retro-Recomp's own code, MIT; Arthur, 27 December 2026: a scan must not be long).

A file is asked several questions before it is a row of the queue: which machine, which games it holds, its identity, its title. Each answer is a
function of its own, right wherever it is called, and each one opened the file again: an Amiga archive about five times, over the network
when it is on a NAS. Around one file (`one_file`) the first reading serves the others (`once`): the bytes and what was worked out from them.

Nothing is kept longer: the scope is one file on one thread, and what it holds goes when it ends, so a scan of thousands holds one file at a time
(one for each file it reads side by side). Outside a scope `once` keeps nothing and reads, as a conversion must: it reads what it converts."""
from __future__ import annotations

import contextlib
import os
import threading

_HELD = threading.local()


@contextlib.contextmanager
def one_file():
    """The questions asked of one file by a scan, on this thread. A scope inside another is the same one."""
    if getattr(_HELD, 'answers', None) is not None:
        yield
        return
    _HELD.answers = {}
    try:
        yield
    finally:
        _HELD.answers = None


def once(path, what: str, make):
    """`make()`, or what it gave earlier in this scope for the same file and the same question. An error is never kept: the
    file is asked again. The caller changes nothing of what it is given."""
    answers = getattr(_HELD, 'answers', None)
    if answers is None:
        return make()
    key = (os.path.normcase(os.fspath(path)), what)
    if key not in answers:
        answers[key] = make()
    return answers[key]
