"""What the round trips measured before a match say of a link, and when they are enough to choose the input delay.

The delay is chosen once, before frame 0, and kept for the whole match. Half a second of PINGs is enough on a calm link, but one pause
in it (a Wi-Fi hiccup, a PC busy starting the game) holds every answer that was on its way and lets them come together: twenty late
answers that say one thing. On 30 December 2026 such a pause gave a match a delay of 10 frames, the most, on a link that needed 2.

So the measure looks for a **silence**: no answer for `SILENCE` seconds, then answers that waited for its end. After one, or when the
answers spread widely, it goes on to `MOST` seconds, so that each thing weighs what it takes of the time and not of half a second. A
silence that stayed alone is left out. One that came again is what the link does (a bad Wi-Fi stands still several times a second):
nothing is left out then, nor ever an answer late by itself, nor a link slow all along. A calm link is measured exactly as before.

What three seconds cannot tell apart: one pause, and a link that stands still every two or three seconds or more. (Two seconds, the first
choice, saw one stop only of a Wi-Fi that stops about once a second in one match out of five: review of 30 December 2026, B3.)

Pure functions of (when an answer came, its round trip) and of a clock the caller gives: no socket, no thread, nothing on the wire.
"""
from __future__ import annotations

from dataclasses import dataclass
import statistics

PROBE_EVERY = 0.025          # seconds between two PINGs of the gate
FEWEST = 5                   # answers without which nothing is said of a link
MOST = 3.0                   # seconds: an irregular link is not measured longer than this, once it has answers enough
KEPT_ANSWERS = 140           # the latest answers looked at (MOST seconds of PINGs, and a little)
SILENCE = 0.1                # seconds without an answer, then answers this late: the link, or a PC, stood still
LATE_MS = 50.0               # a round trip this far above the middle one is late
IRREGULAR_MS = 50.0          # nine answers in ten are within this of the middle one on a link that is not irregular


def link_estimate(samples) -> tuple[float, float]:
    """(one way, jitter) in ms of a link from its round trips: half the median, and half the spread from the median to the
    90th percentile. A lone spike (a Wi-Fi hiccup, a busy PC during the probe) moves neither: on 17 Nov 2026 the worst of a
    few samples made a LAN room with 150 ms of simulated round trip choose a delay of 10 frames instead of 2."""
    middle, high = _middle_and_high(samples)
    return middle / 2, max(0.0, high - middle) / 2


def _middle_and_high(samples) -> tuple[float, float]:
    ordered = sorted(samples)
    return statistics.median(ordered), ordered[min(len(ordered) - 1, int(0.9 * (len(ordered) - 1)))]


@dataclass(frozen=True)
class Measure:
    settled: bool                # enough to choose the delay
    kept: tuple = ()             # the round trips that count, ms
    seconds: float = 0.0         # from the first PING answered to now
    pause_ms: float = 0.0        # the silence left out: how late it made its first answer (0: none)
    held: int = 0                # ... and how many answers it held
    silences: int = 0            # how many there were
    irregular: bool = False      # silences that came again, or answers that spread widely

    def __str__(self) -> str:
        """The figures of one link for a log, in English."""
        middle, high = _middle_and_high(self.kept)
        late = sum(1 for rtt in self.kept if rtt > middle + LATE_MS)
        text = (f'{len(self.kept)} answers in {self.seconds:.1f} s, half within {middle:.0f} ms, nine in ten within {high:.0f} ms, '
                f'slowest {max(self.kept):.0f} ms, {late} late')
        if self.held:
            text += f'; one pause of {self.pause_ms:.0f} ms not counted ({self.held} answers held)'
        elif self.silences:
            text += f'; it stood still {self.silences} times'
        return text + ('; irregular link' if self.irregular else '')


def _silences(answers) -> list[tuple[float, list[int]]]:
    """The silences in answers sorted by arrival: (how late its latest answer was, the answers it held)."""
    found = []
    quickest = min(rtt for _came, rtt in answers) / 1000.0
    before = min(came - rtt / 1000.0 for came, rtt in answers) + quickest       # when the first answer was due
    for index, (came, _rtt) in enumerate(answers):
        if came - before >= SILENCE:
            held = [at for at in range(index, len(answers)) if answers[at][0] - answers[at][1] / 1000.0 < came]
            others = [rtt for at, (_came, rtt) in enumerate(answers) if at not in held]
            if len(others) >= FEWEST:
                usual = statistics.median(others)
                worst = max(answers[at][1] for at in held) - usual if held else 0.0
                if worst >= SILENCE * 1000.0:
                    found.append((worst, held))
        before = came
    return found


def measure(answers, now: float, probe_seconds: float) -> Measure:
    """What `answers` ((when it came, its round trip in ms), seconds on the clock of `now`) say of the link at `now`."""
    answers = sorted(answers)
    enough = max(FEWEST, probe_seconds / PROBE_EVERY)
    if len(answers) < enough:
        return Measure(False)
    seconds = now - min(came - rtt / 1000.0 for came, rtt in answers)
    silences = _silences(answers)
    pause_ms, held = silences[0] if len(silences) == 1 else (0.0, [])
    kept = tuple(rtt for at, (_came, rtt) in enumerate(answers) if at not in held)
    middle, high = _middle_and_high(kept)
    irregular = len(silences) > 1 or high - middle > IRREGULAR_MS
    settled = len(kept) >= enough and not silences and not irregular
    if seconds >= MOST:                     # long enough, unless it stands still at this very moment: its end says how long
        settled = now - answers[-1][0] < SILENCE
    return Measure(settled, kept, seconds, pause_ms, len(held), len(silences), irregular)
