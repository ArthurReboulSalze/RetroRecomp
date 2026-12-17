"""One rule for « tell the window at most every so often »: a progress line or event is let through when `every` seconds
passed since the last one let through, and always the first, a change of `key` (a new stage, a new download) and the last
(`final`). The callers keep their own period and their own end rule through the arguments; nothing here sleeps or starts
a thread (1.15.2 coherence pass, #5: the closure had six copies)."""
import time


class Throttle:
    def __init__(self, every: float, clock=time.monotonic):
        self.every = every
        self.clock = clock
        self.at = None            # when the last one went through; None: nothing yet, so the first goes
        self.key = None

    def due(self, key=None, final=False) -> bool:
        """True (and the moment is recorded) for the first call, a different `key`, a `final` one, or `every` seconds
        after the last one let through; False otherwise, and nothing is recorded. `final` is a bool or a function, which is
        asked only when the first three tests did not already say yes (a stage's total is not always a number)."""
        now = self.clock()
        if not (self.at is None or key != self.key or now - self.at >= self.every or (final() if callable(final) else final)):
            return False
        self.at, self.key = now, key
        return True
