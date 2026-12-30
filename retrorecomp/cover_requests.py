"""The box-art requests and their application to the exported games, without an interface: which games wait for an image
(CoverRequests), how a given image is read (read_cover), and the worker that rewrites an executable's icon with it
(CoverApplier, cover_apply.py: never a reconversion only for a cover). Shared by the Tk window (gui_covers.py) and the bridge
of the Rust interface (ui_bridge_games.py); the host gives `messages`, `tr`, `game_running` and `line`."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import threading

TITLE_LIMIT = 120


def clean_typed(text: str) -> str:
    """What the player typed, as a search title: spaces collapsed, controls dropped, bounded. '' when nothing is left."""
    text = ''.join(ch if ord(ch) >= 32 and ord(ch) != 127 else ' ' for ch in str(text or ''))
    return ' '.join(text.split())[:TITLE_LIMIT]


# The file types of the converter's box-art reader (artwork.FORMATS), the ones the file pickers offered before.
COVER_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.ico')
# The statuses a converted game can end with and still have an export to give a cover to.
EXPORTED = ('success', 'current', 'existing')


class CoverRefused(ValueError):
    """An image the window does not accept; `key` is the message shown on the game's row."""

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def box_art_missing(report: dict) -> bool:
    """True when a conversion report says the game was given no box art: the lookup came back empty, or a title screen
    or an in-game picture stood in. A cover the player chose, and icons turned off in Options, are never « missing »."""
    art = report.get('artwork') if isinstance(report, dict) else None
    if not isinstance(art, dict):
        return False
    if art.get('source') in ('disabled', 'explicit', 'forced'):
        return False
    if art.get('stand_in') or not art.get('embedded'):      # a machine's or Retro-Recomp's icon is not the box
        return art.get('source') == 'missing'
    return art.get('media_style') in ('title', 'snapshot')


def read_cover(path: Path) -> bytes:
    """The image's bytes, read and decoded as the converter's box-art reader reads them; CoverRefused otherwise."""
    from .artwork import ArtworkError, _read_image
    path = Path(path)
    if path.suffix.lower() not in COVER_EXTENSIONS:
        raise CoverRefused('cover_ask_refused_type')
    try:
        return _read_image(path)
    except (ArtworkError, OSError, ValueError):
        raise CoverRefused('cover_ask_refused_image') from None


@dataclass
class CoverRequest:
    """One game of the window. `game` has a title and a system (a Compiled Games entry; for `queue`, the queue's
    BatchItem); `source` is its ROM (None when it cannot be found); `row` its queue row, if any."""
    game: object
    source: Path | None
    row: str | None = None
    kind: str = 'missing'      # missing, queue, card
    state: str = 'waiting'     # waiting, chosen (queue), ready, applying, applied, skipped, failed
    message: str = ''          # a refusal or a failure, shown on the row
    payload: bytes | None = field(default=None, repr=False)     # the image given
    current: bytes | None = field(default=None, repr=False)     # the cover the game has now, when known

    @property
    def key(self):
        if self.kind == 'queue':
            return ('row', self.row)
        return (self.game.system, self.game.identity)


class CoverRequests:
    """The games of the window, in the order they came. No Tk here."""

    def __init__(self):
        self.entries: dict[tuple[str, str], CoverRequest] = {}
        self.declined = False      # the player closed the « not found » games: the rest of this batch is not asked for

    def add(self, game, source, row=None, kind='missing', current=None):
        """List a game; the request already listed for it when it is still open; None for a game without box art
        after the player closed the window during this batch."""
        request = CoverRequest(game, Path(source) if source else None, row, kind, current=current)
        if kind == 'missing' and self.declined:
            return None
        listed = self.entries.get(request.key)
        if listed is not None and listed.state not in ('chosen', 'applied', 'skipped', 'failed'):
            listed.row = row or listed.row
            if kind != 'missing':
                listed.kind, listed.current = kind, current if current is not None else listed.current
                listed.source = listed.source or request.source
            return listed
        self.entries[request.key] = request
        return request

    def give(self, key, payload):
        request = self.entries[key]
        if request.state == 'applying':
            return None            # its cover is being applied: a new image waits for the next round
        request.payload, request.message = payload, ''
        request.state = 'chosen' if request.kind == 'queue' else 'ready'
        return request

    def refuse(self, key, message):
        request = self.entries[key]
        request.message = message
        return request

    def skip(self, key):
        request = self.entries[key]
        if request.state in ('waiting', 'failed'):
            request.state, request.message = 'skipped', ''
        return request

    def close(self):
        """The window is closed. The games without box art still waiting are skipped, and so are the later ones of this
        batch; a game opened to choose its cover leaves the window unchanged. The images already given are applied."""
        if any(request.kind == 'missing' for request in self.entries.values()):
            self.declined = True
        for key, request in list(self.entries.items()):
            if request.state == 'waiting':
                if request.kind == 'missing':
                    request.state = 'skipped'
                else:
                    del self.entries[key]

    def take_ready(self):
        """The games whose image is waiting to be applied and whose ROM is known, now marked as being applied."""
        ready = [request for request in self.entries.values() if request.state == 'ready' and request.source]
        for request in ready:
            request.state = 'applying'
        return ready

    def finished(self, key, succeeded, message=''):
        request = self.entries.get(key)
        if request is None or request.state != 'applying':
            return None
        request.state, request.message = ('applied', '') if succeeded else ('failed', message)
        return request

    def new_batch(self):
        """A new batch asks again; the games already settled leave the window, those still open stay."""
        self.declined = False
        self.entries = {key: request for key, request in self.entries.items()
                        if request.state in ('waiting', 'ready', 'applying')}

    def pending(self):
        return any(request.state in ('ready', 'applying') for request in self.entries.values())

    def open(self):
        return [request for request in self.entries.values() if request.state == 'waiting']


def target_request(requests, keys):
    """The game a drop is for: the row under the pointer (`keys`, from the innermost widget outwards), else the only
    game still waiting. None when it cannot be told."""
    for key in keys:
        if key in requests.entries:
            return requests.entries[key]
    waiting = requests.open()
    return waiting[0] if len(waiting) == 1 else None


def saved_card_cover(game) -> bytes | None:
    """The image the game card keeps (game_details.Cards), read without any lookup; None when it has none."""
    try:
        from .game_details import Cards
        path = Cards().folder(game) / 'cover.png'
        return path.read_bytes() if path.is_file() else None
    except (OSError, ValueError, KeyError):
        return None


def image_bytes(path) -> bytes | None:
    try:
        return read_cover(Path(path))
    except (CoverRefused, OSError, TypeError):
        return None


class CoverApplier:
    """The covers given to exported games, into their executables (cover_apply.py), one run at a time."""

    # -- the front-end's covers in the executables (cover_apply.py) ---------------------------------------------------
    def cover_game_busy(self, game):
        """A conversion of this game is waiting or running on the line, or the converter started it and it still runs."""
        from .core import executable_name
        if self.game_running(game):
            return True
        line = getattr(self, 'line', None)
        if line is None:
            return False
        keys = {('id', game.system, game.identity), ('name', game.system, executable_name(game.title).casefold()),
                ('name', game.system, Path(game.executable).stem.casefold())}
        with line.condition:
            entries = [*line.rows, *line.tasks]
            return any(entry.state != 'done' and entry.keys & keys for entry in entries)

    def cover_apply_plan(self, games):
        """{'ready': [(game, image)], 'without': [...], 'busy': [...], 'same': [...]} for `games`: the image is the cover the
        front-end shows from the game's card (found online or chosen); a game without one, converting, or already showing
        that very image in its executable is left out."""
        from .cover_apply import plan
        return plan(games, self.cover_game_busy)

    def apply_front_end_covers(self, games, confirm):
        """« Apply the front-end covers to the games »: the plan, then `confirm(text, go)` asks (the front-end's overlay or a
        dialog) and `go()` starts the work. Nothing is asked when nothing would change: the sentence says why."""
        plan = self.cover_apply_plan(games)
        text = self.tr('cover_apply_question', count=len(plan['ready']), without=len(plan['without']),
                       busy=len(plan['busy']), same=len(plan['same']))
        if not plan['ready']:
            self.messages.put(('log', self.tr_en('cover_apply_question', count=len(plan['ready']), without=len(plan['without']),
                                                 busy=len(plan['busy']), same=len(plan['same']))))
            confirm(text, None)
            return
        confirm(text, lambda: self.start_cover_apply(plan['ready']))

    def start_cover_apply(self, jobs, each=None):
        """Apply each (game, image) in turn on a thread of its own; `each(outcome)` (any thread) follows every game, and the
        end posts one summary line. One run at a time: a second request waits for the first to end. `covers_writing` (done, total)
        says how far it is, before each game and once it is over, whatever ended it."""
        from .cover_apply import apply_cover
        from .paths import data_directory
        work = data_directory() / 'cover-apply'
        work.mkdir(parents=True, exist_ok=True)
        lock = getattr(type(self), '_cover_apply_lock', None)
        if lock is None:
            lock = type(self)._cover_apply_lock = threading.Lock()

        def worker():
            from .core import outside_conversions
            with lock, outside_conversions():       # the window's own work: a batch's Pause and Stop leave its UPX alone (R3)
                try:
                    applied, refused = 0, 0
                    for done, (game, image) in enumerate(jobs):
                        self.messages.put(('covers_writing', done, len(jobs)))
                        if image is None:
                            refused += 1
                            continue
                        outcome = apply_cover(game, image, work=work, busy=self.cover_game_busy,
                                              emit=lambda text: self.messages.put(('log', text)))
                        applied += outcome.applied
                        refused += not outcome.applied
                        if not outcome.applied:
                            self.messages.put(('log', self.tr_en('cover_apply_left', title=game.title,
                                                                 reason=self.en.cover_apply_reason(outcome))))
                        if each is not None:
                            each(outcome)
                        self.messages.put(('cover_applied', game))
                    self.messages.put(('log', self.tr_en('cover_apply_done', applied=applied, refused=refused)))
                    self.messages.put(('collection_changed',))
                finally:
                    self.messages.put(('covers_writing', len(jobs), len(jobs)))
        threading.Thread(target=worker, daemon=True).start()

    def cover_apply_reason(self, outcome):
        """The sentence of a game left as it was (its reason key, and the detail when there is one)."""
        text = self.tr(outcome.reason) if outcome.reason else ''
        return f'{text} ({outcome.detail})' if outcome.detail and outcome.reason == 'cover_apply_failed' else text

    def undo_applied_cover(self, game):
        """« Undo the applied cover »: the executable kept by the last apply comes back (one level)."""
        from .cover_apply import undo_cover
        outcome = undo_cover(game, busy=self.cover_game_busy)
        if outcome.applied:
            from .game_details import Cards
            Cards().restore_cover(game)         # the box art removed with that apply comes back with the file
        self.messages.put(('log', self.tr_en('cover_undo_done', title=game.title) if outcome.applied else
                           self.tr_en('cover_apply_left', title=game.title, reason=self.en.cover_apply_reason(outcome))))
        self.messages.put(('cover_applied', game))
        self.messages.put(('collection_changed',))

    @staticmethod
    def cover_undo_possible(game):
        from .cover_apply import BACKUP
        return Path(game.executable + BACKUP).is_file()
