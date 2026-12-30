"""What the window shows while games are made for the phone (event `phone_work`, both window styles): one state, whole each time, from the first second a game is
asked for to the end of its sending, with no gap between two games. `ui_bridge_phone.py` says what happens; this keeps it, counts the games of one run and tells the
window when something changed, a few times a second at most.

    {'title', 'system', 'key', 'step', 'pass', 'passes', 'done', 'total', 'number', 'count', 'beside', 'stop'}

`step`: waiting (for the line, or its turn), tools (the Android files, the first time), converting, checking, building (for Android), sending. `done` and `total` only
where they can be counted: the bytes of the tools and of a sending, the compiled files of a build; 0, 0 else. `pass`: the conversion's, 0 when it said none.
`beside`: the row of the queue whose two games are made. An interface module: no game reads it."""
from __future__ import annotations

import threading

EVERY = 0.25


class Work:
    def __init__(self, tell, asked=lambda: [], stoppable=lambda: False):
        """`tell(state or None)`; `asked()`: [(key, title, system)] asked for on this computer and not made yet, but for the queue's rows."""
        self.tell, self.asked, self.stoppable = tell, asked, stoppable
        self.lock = threading.Lock()
        self.made, self.sent, self.wanted, self.run = {}, {}, {}, {}
        self.tools, self.last = None, None
        self.ticks = self.poked = False
        self.closed = tell is None

    # --- what happens

    def making(self, key, title, system, progress, beside=False):
        with self.lock:
            self.made[key] = title, system, progress, beside
        self.poke()

    def over(self, key):
        """Made, failed or stopped."""
        with self.lock:
            self.made.pop(key, None)
        self.poke()

    def fetching(self, done=0, total=0):
        """The Android files come; None once they are there."""
        with self.lock:
            self.tools = None if done is None else (done, total)
        self.poke()

    def asks(self, phone, rows):
        """What this phone still waits for, in the order it gets them; none: its visit is over. Said between two games only: nothing is on its way
        then, and a game taken back while it was sent leaves nothing behind."""
        with self.lock:
            self.sent.pop(phone, None)
            self.wanted[phone] = [(row['key'], row['title'], row['system']) for row in rows]
            if not rows:
                del self.wanted[phone]
        self.poke()

    def sending(self, phone, row, done, total):
        with self.lock:
            self.sent[phone] = row['key'], row['title'], row['system'], done, total
        self.poke()

    def left(self, phone, key=None):
        """This game arrived there or failed; no key: the phone went."""
        with self.lock:
            self.sent.pop(phone, None)
            self.wanted[phone] = [one for one in self.wanted.get(phone, ()) if key is not None and one[0] != key]
            if not self.wanted[phone]:
                del self.wanted[phone]
        self.poke()

    def dropped(self, key):
        """Its cross: it was never one of this run."""
        with self.lock:
            self.run.pop(key, None)
        self.poke()

    # --- what is shown

    def state(self) -> dict | None:
        asked, stop = self.asked(), self.stoppable()
        with self.lock:
            left = {key: (title, system) for key, title, system in asked}
            for rows in self.wanted.values():
                left.update((key, (title, system)) for key, title, system in rows)
            left.update((key, (title, system)) for key, title, system, _, _ in self.sent.values())
            left.update((key, (title, system)) for key, (title, system, _, beside) in self.made.items() if not beside)
            if not left:
                self.run = {}
            self.run.update(dict.fromkeys(left))
            done, count = sum(key not in left for key in self.run), len(self.run)
            # the one that is made comes first, then the one that goes, then the first that waits; the queue's own last
            made = sorted(self.made.items(), key=lambda one: one[1][3])
            shown = {'pass': 0, 'passes': 0, 'done': 0, 'total': 0, 'number': done + 1, 'count': count, 'beside': False, 'stop': stop}
            if made and not (made[0][1][3] and left):
                key, (title, system, progress, beside) = made[0]
                shown.update(progress.work())
                if self.tools is not None:
                    shown.update({'step': 'tools', 'done': self.tools[0], 'total': self.tools[1]})
                if beside:
                    shown.update(number=1, count=1, beside=True, stop=False)
            elif self.sent:
                key, title, system, sent, size = next(iter(self.sent.values()))
                shown.update(step='sending', done=sent, total=size, stop=False)
            elif left:
                key, (title, system) = next(iter(left.items()))
                shown['step'] = 'waiting'
            else:
                return None
            return {**shown, 'key': key, 'title': title, 'system': system}

    def poke(self):
        """Something changed: the window is told now, then as long as anything goes on."""
        with self.lock:
            self.poked = True
            if self.ticks or self.closed:
                return
            self.ticks = True
        threading.Thread(target=self._tick, daemon=True, name='retro-recomp-phone-work').start()

    def close(self):
        with self.lock:
            self.closed = True

    def _tick(self):
        pause = threading.Event()
        while True:
            with self.lock:
                self.poked = False
            state = self.state()
            if state != self.last:
                self.last = state
                self.tell(state)
            with self.lock:
                if self.closed or state is None and not self.poked:
                    self.ticks = False
                    return
            pause.wait(EVERY)
