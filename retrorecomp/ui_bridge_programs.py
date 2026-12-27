"""The front-end's « Other » category for the Rust window (gui/src/other.rs, other_card.rs): the list, the card that adds or changes a program, its
pictures, its start and its end. The file and its rules are other_programs.py's, what a shortcut holds other_shortcuts.py's, the start
other_start.py's.

The card works on a draft kept here (`op_program_read`, `op_program_edit`): the window sends back its number, a name and the player's choices, never a path to
save. Events: `programs_changed` (the list, or whether one is there), `played` when what was started has ended."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace

from . import other_programs, other_shortcuts, other_start
from .cover_requests import image_bytes
from .game_logs import swallowed
from .game_presence import THERE, Presence
from .other_programs import LINK, SYSTEM, Refused
from .transfers import transfer
from .ui_bridge_bundles import background

PICTURE_SIDE = 1024
# A start holds the pad and the next start at least this long: the program's window is on its way, whether or not it can be followed.
LEAST_HELD = 4.0
ASKED_EVERY = 0.5
ASKED_AGAIN = 2.0       # the list could not be opened: it is read again this often, until it can


class ProgramServices:
    """Mixin of ui_bridge.Bridge."""

    def programs_setup(self):
        self.programs_file, self.programs_waiting = None, False
        self.programs_away = set()                  # the keys whose file did not answer, or is gone
        self.programs_presence = Presence(self.programs_told)
        self.program_draft, self.program_number = None, 0
        self.program_running = None                 # (key, what follows it)
        self.programs_lock = threading.Lock()

    def programs(self) -> other_programs.Programs:
        with self.programs_lock:
            if self.programs_file is None:
                self.programs_file = other_programs.Programs()
            return self.programs_file

    def refuse(self, error):
        return ValueError(self.tr(str(error)))

    def program(self, key):
        program = self.programs().get(key)
        if program is None:
            raise ValueError(self.tr('other_gone'))
        return program

    # --- the list -----------------------------------------------------------------------------------------------------
    def op_programs(self):
        """The programs, as the window's games are told (ui_bridge_games.game_record), and whether each was there when last asked."""
        programs = self.programs()
        if programs.held:
            self.programs_wait(programs)
        found = programs.all()
        self.programs_present(found)
        return {'programs': [{'key': program.key, 'executable': program.target, 'system': SYSTEM, 'identity': program.id, 'title': program.name,
                              'file': program.shown, 'favorite': program.favorite, 'modified': int(program.added * 1e9),
                              'status': 'missing' if program.key in self.programs_away else 'covered', 'target': ''} for program in found]}

    def programs_wait(self, programs):
        """The list is held by another program: one thread, whatever the window asks meanwhile, reads it until it can, and only then tells the window."""
        with self.programs_lock:
            if self.programs_waiting:
                return
            self.programs_waiting = True

        def wait():
            try:
                while programs.held:
                    time.sleep(ASKED_AGAIN)
                    programs.read()
            finally:
                self.programs_waiting = False
            self.channel.event('programs_changed')
        threading.Thread(target=wait, daemon=True, name='retro-recomp-programs-held').start()

    def programs_present(self, programs=None, local=False):
        """Are their files there? Asked place by place from threads (game_presence.py): a drive that sleeps keeps nobody waiting."""
        programs = self.programs().all() if programs is None else programs
        self.programs_presence.ask([program for program in programs if program.kind != LINK], only_local=local)

    def programs_told(self, programs, answers):
        there = {program.key for program in programs if answers.get(program.target) == THERE}
        away = {program.key for program in programs} - there
        with self.programs_lock:
            before = set(self.programs_away)
            self.programs_away = (self.programs_away | away) - there
            changed = before != self.programs_away
        if changed:
            self.channel.event('programs_changed')

    def op_program_favorite(self, keys, value):
        try:
            self.programs().favorite(keys, bool(value))
        except Refused as error:
            raise self.refuse(error) from None
        return {}

    def op_program_remove(self, key):
        """« Remove from the list »: the program itself is not touched."""
        try:
            self.programs().remove(key)
        except Refused as error:
            raise self.refuse(error) from None
        with self.programs_lock:
            self.programs_away.discard(key)
        self.channel.event('programs_changed')
        return {}

    # --- the card -----------------------------------------------------------------------------------------------------
    @staticmethod
    def program_thumbnail(payload):
        """The PNG the window reads for one of these pictures; None for one that is damaged or beyond the bounds."""
        from .ui_bridge_games import thumbnail
        return thumbnail(other_shortcuts.image_png(payload, PICTURE_SIDE)) if payload else None

    def draft_shown(self) -> dict:
        thumbnail, draft = self.program_thumbnail, self.program_draft
        return {'draft': draft.number, 'key': draft.key, 'program': draft.choice.target, 'name': draft.choice.name,
                'picture': thumbnail(draft.picture), 'icon': thumbnail(draft.icon)}

    def draft(self, number):
        if self.program_draft is None or self.program_draft.number != number:
            raise ValueError(self.tr('other_not_kept'))
        return self.program_draft

    @background
    def op_program_read(self, path, draft=None):
        """A file the player just chose: what the card shows of it. `draft`: in the place of that card's program, whose name and picture stay."""
        try:
            choice = other_shortcuts.read(path)
        except Refused as error:
            raise self.refuse(error) from None
        if draft is None:
            self.program_number += 1
            self.program_draft = SimpleNamespace(number=self.program_number, key=None, choice=choice, picture=None, icon=choice.icon, new_picture=False)
        else:
            now = self.draft(draft)
            now.choice, now.icon = choice, choice.icon or b''       # another program: never the icon of the one before
        return self.draft_shown()

    @background
    def op_program_edit(self, key):
        """The card of a program of the list."""
        program, programs = self.program(key), self.programs()
        choice = other_shortcuts.Choice(program.name, program.kind, program.target, program.arguments, program.folder)
        self.program_number += 1
        self.program_draft = SimpleNamespace(number=self.program_number, key=key, choice=choice, picture=programs.picture(program), icon=programs.icon(program),
                                             new_picture=False)
        return self.draft_shown()

    @background
    def op_program_find(self, key, path):
        """« Find it again »: the file the player chose for a program that is gone; its name and its picture stay."""
        program = self.program(key)
        try:
            choice = other_shortcuts.read(path)
            self.programs().save(choice, program.name, icon=choice.icon or b'', identity=program.id)
        except Refused as error:
            raise self.refuse(error) from None
        self.programs_told([self.program(key)], {choice.target: THERE})
        self.channel.event('programs_changed')
        return {'key': key}

    @background
    def op_program_picture(self, draft, path):
        """A picture the player chose for it."""
        now = self.draft(draft)
        payload = image_bytes(path)
        picture = other_shortcuts.image_png(payload, PICTURE_SIDE) if payload else None
        if picture is None:
            raise ValueError(self.tr('cover_ask_refused_image'))
        now.picture, now.new_picture = picture, True
        return self.draft_shown()

    @background
    def op_program_cover(self, draft, name):
        """« Find a cover online »: the name on the card, asked of the box-art services (other_covers.py). Only on the player's press."""
        now = self.draft(draft)
        from . import other_covers
        try:
            with transfer('covers'):
                payload = other_covers.find(str(name or '')[:120])
        except Exception as error:
            swallowed('cover of a program', error, ValueError, OSError)
            payload = None
        picture = other_shortcuts.image_png(payload, PICTURE_SIDE) if payload else None
        if picture is None:
            raise ValueError(self.tr('other_no_cover'))
        now.picture, now.new_picture = picture, True
        return self.draft_shown()

    @background
    def op_program_save(self, draft, name):
        """« Add » or « Save »."""
        now = self.draft(draft)
        try:
            program = self.programs().save(now.choice, name or now.choice.name, now.picture if now.new_picture else None, now.icon,
                                           now.key.partition(':')[2] if now.key else None)
        except Refused as error:
            raise self.refuse(error) from None
        self.program_draft = None
        self.programs_told([program], {program.target: THERE})      # chosen a moment ago; asked again with the others
        self.channel.event('programs_changed')
        return {'key': program.key}

    # --- pictures of the wall ----------------------------------------------------------------------------------------
    def program_picture(self, key):
        program = self.programs().get(key)
        return self.programs().picture(program) if program else None

    def program_icon(self, key):
        """Its icon as kept when it was added; read again from a program of this PC when the copy is lost."""
        program = self.programs().get(key)
        if program is None:
            return None
        kept = self.programs().icon(program)
        if kept is None and program.kind != LINK and key not in self.programs_away:
            kept = other_shortcuts.icon(program.target)
        return kept

    # --- its start and its end ---------------------------------------------------------------------------------------
    @background
    def op_program_start(self, key, owner=0):
        """Start one: `played` once it and what it started have ended, or once the window says it is back in front (op_program_left). `owner`: the
        window's handle, over which Windows asks for administrator rights; nothing else starts while it asks."""
        program = self.program(key)
        if self.game_process is not None and self.game_process.poll() is None:
            return {'started': False}
        with self.programs_lock:
            if self.program_running is not None:
                return {'started': False}
            running = self.program_running = SimpleNamespace(key=key, left=threading.Event())
        try:
            follow = other_start.start(program, int(owner) if isinstance(owner, (int, float)) else 0)
        except other_start.Cancelled:
            self.program_running = None
            return {'started': False}
        except Refused as error:
            self.program_running = None
            if str(error) == 'other_gone':
                self.programs_told([program], {})
            raise self.refuse(error) from None
        except BaseException:
            self.program_running = None
            raise
        began = time.monotonic()
        try:
            self.played_memory().mark_played(program)
        except Exception as error:                  # it is started: only its date is lost
            swallowed('last played', error)

        def watch():
            try:
                while not (running.left.is_set() or follow.ended()):
                    time.sleep(ASKED_EVERY)
            except Exception as error:
                swallowed('following a program', error)
            finally:
                follow.leave()
            time.sleep(max(0.0, LEAST_HELD - (time.monotonic() - began)))
            self.program_running = None
            self.channel.event('played', key=key)
        threading.Thread(target=watch, daemon=True, name='retro-recomp-program').start()
        return {'started': True, 'followed': follow.followed}

    def op_program_left(self):
        """The window stayed in front: whatever still runs (a launcher that keeps running, a program left open), the front-end is the player's again."""
        running = self.program_running
        if running is not None:
            running.left.set()
        return {}
