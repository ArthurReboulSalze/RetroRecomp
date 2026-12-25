"""A finished conversion whose test routes hardly show a picture: said in words, never refused.

A conversion compares the native game with the same machine interpreted. When the machine itself shows a black screen both sides agree, and
the game was delivered as validated: Impact on the Amiga (a player's report, 3 December 2026) had 1 non-black picture in 3,600 and its
processor 97 % interpreted. The converters refuse a route whose picture never changes at all, and `conversion_gates.route_warnings` names each
route whose picture stops early. This module looks at the whole game, from figures the report already holds, in the one place every machine's
report passes (batch.py): a game is named when EVERY route it can judge is still or black. One such route is ordinary (a title waiting for a
button, a menu, an attract screen), so it names nothing.

A judge module (`stamp_inputs.JUDGE_MODULES`): it reads a report and writes words, so it is in no stamp.

The thresholds were chosen on the 2,736 distinct conversion reports of the owner's PC (3 December 2026). Each game once, its newest report, the
authored test programs left out as far as their names tell: 409 left, of which 408 can be judged, and ten are named. Six are test programs
of the Game Boy Color whose names did not tell. Three are games that did not start at that release, as their pages say: Micro Machines and
Shining Force II (1.6.8, cartridge parts not modelled then) and California Games (1.7.1, a guru at boot). The last is a Super Mario Bros. 3
file of a proof, whose freeze at frame 9 is not explained here. No game known to play is named.
"""
from __future__ import annotations

from .conversion_gates import STALLED_SHARE

BLACK_SHARE = 0.05             # fewer than one picture in twenty that is not all black
# Atari ST dumps seen not to run on EmuTOS, the free TOS a conversion takes when the player gave none, and seen to run on Atari's TOS 1.04
# (conversions and headless runs of 13 November and 21 December 2026), by the report's `source_identity`. Their routes can move as a game's
# do (Pharaoh III's "Panic" screen answers the keys), so no figure tells. Only the dump that was run is named.
NEEDS_ATARI_TOS = frozenset((
    'b4405614f56831f8ac1b470bdd93f3bb8fb4eb1ec61f396de89c9e92811ea8f1',     # Turrican II: black after its first intro
    '1f204778eb5298535821944c74f2cc2d1f853bdfbfad33de63924ba8abb77805',     # Metro-Cross: a blank screen
    '1d04ed8256e85f30930c20cd9f9c4f07a8bf4aa89339cef334d8f14a22e93219',     # Pharaoh III: EmuTOS "Panic: Bus Error"
))
MIN_FRAMES = 300               # a shorter route (a test program, a probe) says nothing about a game
INTERPRETED_PERCENT = 50       # from here on the interpreted share is worth saying beside a still or black picture, never alone


def routes(report: dict) -> list:
    """The liveness records of a report's routes, whichever way its machine writes them."""
    rows = [row['liveness'] for row in report.get('final_checks') or [] if isinstance(row, dict) and isinstance(row.get('liveness'), dict)]
    live = report.get('liveness')
    if not rows and isinstance(live, list):
        rows = [row for row in live if isinstance(row, dict)]
    elif not rows and isinstance(live, dict):
        rows = [row for row in live.values() if isinstance(row, dict)]
    return rows


def _kind(row: dict) -> str | None:
    """'black', 'still', 'moving', or None when the route cannot be judged (no figure, or too short)."""
    frames, last, shown = row.get('frames'), row.get('last_picture_change_frame'), row.get('nonblack_frames')
    if not isinstance(frames, int) or frames < MIN_FRAMES:
        return None
    if isinstance(shown, int) and shown < frames * BLACK_SHARE:
        return 'black'
    if isinstance(last, int):
        return 'still' if last < frames * STALLED_SHARE else 'moving'
    return 'moving' if isinstance(shown, int) else None


def _tracks_guessed(report: dict) -> bool:
    """A disc image without its sheet (saturn_tracks): some music tracks are a guess, or that there is no other one."""
    disc = report.get('disc')
    listed = disc.get('track_list') if isinstance(disc, dict) else None
    return isinstance(listed, dict) and 'guessed' in listed


def verdict(report: dict, interpreter_percent: float | None = None) -> dict | None:
    """{'kind': 'black', 'still', 'needs_tos' or 'tracks_guessed', 'routes': N, 'interpreted_percent': share or None}, or None for a game there is
    nothing to say about. A black or still game with guessed tracks has 'tracks_guessed': True besides: both are said."""
    if report.get('tos_note') and report.get('source_identity') in NEEDS_ATARI_TOS:        # `tos_note`: it was built on EmuTOS
        return {'kind': 'needs_tos', 'routes': len(routes(report)), 'interpreted_percent': None}
    kinds = [kind for kind in (_kind(row) for row in routes(report)) if kind]
    if not kinds or 'moving' in kinds:
        if _tracks_guessed(report):
            return {'kind': 'tracks_guessed', 'routes': len(routes(report)), 'interpreted_percent': None}
        return None
    share = interpreter_percent if isinstance(interpreter_percent, (int, float)) and interpreter_percent >= INTERPRETED_PERCENT else None
    found = {'kind': 'black' if all(kind == 'black' for kind in kinds) else 'still', 'routes': len(kinds), 'interpreted_percent': share}
    return {**found, 'tracks_guessed': True} if _tracks_guessed(report) else found


def words(found: dict) -> str:
    """The sentence of the report and of the log (English; the window shows it in the player's language, `i18n.LOG_SENTENCES`)."""
    from .i18n import tr
    return tr('route_verdict_' + found['kind'], 'en', log=found['routes'])


def sentences(found: dict) -> list[str]:
    """Every sentence of a verdict, one line of the log each."""
    return [words(found)] + ([words({**found, 'kind': 'tracks_guessed'})] if found.get('tracks_guessed') else [])
