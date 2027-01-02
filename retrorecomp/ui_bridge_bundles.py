"""The bundles of the Rust window's Compiled Games (« Coffret », docs/BUNDLES.md; gui/src/bundle.rs, bundle_app.rs): their rows
among the games, the « Make a bundle… » card, its result, Rename and Delete bundle. Part of the games' services
(ui_bridge_games.GamesServices); the file itself is bundle.py's (making one) and bundle_files.py's (finding, renaming, deleting).

A bundle's record has the games' fields the list reads, empty where it has none (no dump, no scan level, no hints), and `bundle`,
its games' titles: the window tells it from a game by them. Which machines can have bundles is their profile's `bundle_home`,
sent with each machine at the start (`hello`)."""
from __future__ import annotations

import os
from pathlib import Path
import threading

from . import bundle, bundle_files, bundle_format, game_names
from .game_logs import swallowed
from .platforms import build_executable
from .systems import get_profile


def background(method):
    """An operation that answers from a worker (ui_bridge.serve): the network, or a drive, never holds the requests behind it."""
    method.background = True
    return method


def bundle_record(row) -> dict:
    """What the window knows of a bundle."""
    return {'key': row.key, 'executable': row.executable, 'system': row.system, 'identity': '', 'title': row.title, 'level': '',
            'version': row.version, 'compatible': '', 'hints': 0, 'status': row.status, 'favorite': False, 'reportless': False,
            'rebuilt': False, 'target': row.target, 'modified': row.modified, 'size': row.size, 'bundle': row.titles()}


class BundleServices:
    """The bundles' requests of the bridge (op_bundle_*); `self` is the Bridge."""

    bundles: dict = {}                  # {key: bundle_files.BundleFile}: always replaced, never changed in place

    def bundles_setup(self):
        self.bundles = {}
        self.bundle_finder = bundle_files.Finder()
        self.bundle_lock = threading.Lock()         # one look, one bundle made, renamed or deleted at a time
        self.bundles_looked = False
        self.bundle_plans = []

    # --- the list ---------------------------------------------------------------------------------------------------------
    def bundle_records(self) -> list:
        return [bundle_record(row) for row in self.bundles.values()]

    def look_for_bundles(self) -> bool:
        """The bundles beside the games as they are now, from a worker (a drive may be slow); whether the list changed."""
        with self.bundle_lock:
            return self._look_for_bundles()

    def _look_for_bundles(self) -> bool:
        before = {key: bundle_record(row) for key, row in self.bundles.items()}
        games = self.compiled_inventory.snapshot()
        folders = bundle_files.game_folders(games, self.output_folders())
        self.bundles = self.bundle_finder.look(folders, self.bundles.values(), games)
        self.bundles_looked = True
        return before != {key: bundle_record(row) for key, row in self.bundles.items()}

    def bundles_look(self):
        """Look in a worker, unless one looks already; `games_changed` when the list did."""
        def worker():
            if not self.bundle_lock.acquire(blocking=False):
                return
            try:
                changed = self._look_for_bundles()
            except Exception as error:
                swallowed('bundles', error)
                return
            finally:
                self.bundle_lock.release()
            if changed:
                self.channel.event('games_changed')
        threading.Thread(target=worker, daemon=True, name='retro-recomp-bundles').start()

    def bundles_first_look(self):
        if not self.bundles_looked:
            self.bundles_looked = True
            self.bundles_look()

    def bundles_told(self, asked, answers) -> bool:
        """What a drive answered (games_told) for the bundles among `asked`; whether one left, went away or came back."""
        from . import game_presence as here
        rows, changed = dict(self.bundles), False
        for row in asked:
            kept, answer = rows.get(row.key), answers.get(row.executable)
            if kept is None:
                continue
            if answer == here.GONE:
                del rows[row.key]
                changed = True
            elif answer in (here.AWAY, here.THERE):
                status = 'missing' if answer == here.AWAY else 'bundle'
                changed |= kept.status != status
                kept.status = status
        if changed:
            self.bundles = rows
        return changed

    def bundle_picture(self, row) -> str | None:
        """The card's picture of a bundle: its own icon, else its games' covers stacked as its icon is (a Linux file has none)."""
        from .ui_bridge_games import thumbnail
        path = Path(row.executable)
        icon = bundle.game_icon(path)
        if icon is None:
            made = bundle_format.read(path)
            covers = [bundle_format.cover_bytes(path, game) for game in made.games] if made is not None else []
            icon = bundle.stacked_icon(covers) if any(covers) else None
        return thumbnail(icon)

    def bundles_with(self, games) -> list:
        """The bundles that use the saves of these games: « Delete game… » says so."""
        rows = list(self.bundles.values())
        return list(dict.fromkeys(name for game in games for name in bundle_files.holding(rows, game)))

    # --- making one -------------------------------------------------------------------------------------------------------
    def bundle_members(self, keys) -> tuple:
        """(the machine, its members, the shown title of each) for the rows chosen, in their order; a bundle among them is
        refused like any other row that cannot go in."""
        games = self.compiled_inventory.snapshot()
        shown = game_names.shown_titles(games)
        chosen = [row for row in (self.compiled_inventory.games.get(key) or self.bundles.get(key) for key in keys) if row is not None]
        titles = [shown.get(row.key, row.title) for row in chosen]
        system, members = bundle.plan([row.executable for row in chosen], [getattr(row, 'report', '') or None for row in chosen], titles)
        for row, member in zip(chosen, members):
            if row.key in self.bundles:
                member.refused = 'bundle_refused_bundle'
        return system, chosen, members

    @background
    def op_bundle_plan(self, keys):
        """What the « Make a bundle… » card shows: each game chosen, with its cover, or why it is left out; a free name; the
        icon as it will be."""
        from .ui_bridge_games import thumbnail
        system, chosen, members = self.bundle_members(keys)
        kept = [(row, member) for row, member in zip(chosen, members) if not member.refused]
        folder = kept[0][1].executable.parent if kept else None
        machine = get_profile(system).name if system else ''
        covers = [self.member_cover(member) for member in members]
        rows = [{'key': row.key, 'title': member.title, 'refused': member.refused,
                 'size': 0 if member.refused else member.executable.stat().st_size,
                 'cover': thumbnail(cover)} for row, member, cover in zip(chosen, members, covers)]
        name = bundle_files.free_name(folder, self.tr('bundle_default_name', console=machine)) if kept else ''
        launcher = build_executable(bundle.launcher_folder() / 'build', 'bundle_launcher')
        # what the bundle holds beside the games: their covers, and its launcher (not counted before it is built once)
        extra = sum(len(cover or b'') for member, cover in zip(members, covers) if not member.refused)
        extra += launcher.stat().st_size if launcher.is_file() else 0
        return {'machine': machine, 'extra': extra, 'name': name, 'games': rows, 'icon': self.icon_of([member for _, member in kept])}

    @staticmethod
    def member_cover(member):
        """The cover the bundle will hold for this game (bundle.cover_picture); a game left out may have no report."""
        try:
            return bundle.cover_picture(member)
        except (OSError, ValueError):
            return None

    def icon_of(self, members) -> str | None:
        """The icon a bundle of `members` gets, in this order (bundle.stacked_icon), or its games' covers stacked the same way
        where an executable has no icon (Linux)."""
        from .ui_bridge_games import thumbnail
        pictures = []
        for member in members:
            if sum(map(bool, pictures)) == 3:
                break
            pictures.append(bundle.game_icon(member.executable) or self.member_cover(member))
        try:
            return thumbnail(bundle.stacked_icon(pictures))
        except bundle.BundleRefused:
            return None

    @background
    def op_bundle_icon(self, keys):
        """The icon again, the games in another order."""
        games = [game for game in (self.compiled_inventory.games.get(key) for key in keys) if game is not None]
        return {'icon': self.icon_of([bundle.Member(Path(game.executable), None, report=self.report_of(game)) for game in games])}

    @staticmethod
    def report_of(game) -> dict:
        from .compiled_games import read_json
        try:
            return read_json(game.report) if game.report else {}
        except (OSError, ValueError):
            return {}

    @background
    def op_bundle_name(self, key, name):
        """What the name typed meets beside the game `key` (bundle_files.name_state)."""
        return {'name': name, 'state': bundle_files.name_state(Path(self.game(key).executable).parent, name)}

    @background
    def op_bundle_make(self, name, keys, replace=False):
        """Make the bundle of these games, in this order. `replace`: the card said that a bundle of that name is replaced; without
        it, one found there now is told (`exists`) and nothing is made."""
        _, chosen, members = self.bundle_members(keys)
        kept = [member for member in members if not member.refused]
        if kept and not replace and bundle_files.name_state(kept[0].executable.parent, name) == 'bundle_replaces':
            return {'exists': True}
        try:
            with self.bundle_lock:
                made = bundle.assemble(name, [row.executable for row in chosen], reports=[member.report_path for member in members],
                                       titles=[member.title for member in members], emit=self.log)
                self._look_for_bundles()
        except bundle.BundleRefused as refusal:
            raise self.refused(refusal) from refusal
        row = self.bundles.get(os.path.normcase(os.path.abspath(made.bundle)))
        shown = made.bundle.name[:-4] if made.bundle.name.lower().endswith('.exe') else made.bundle.name
        self.log_tr('bundle_made', name=shown, count=len(made.included))
        for title, _, reason in made.refused:
            self.log_tr('bundle_left_out', title=title, reason=self.tr_en(reason))
        for warning in made.warnings:
            self.log(f'Bundle: {warning}')
        self.channel.event('games_changed')
        return {'key': row.key if row else '', 'name': shown, 'machine': get_profile(made.manifest['system']).name,
                'size': made.bundle.stat().st_size, 'titles': made.included, 'folder': str(made.bundle.parent),
                'picture': self.bundle_picture(row) if row else None,
                'refused': [{'title': title, 'reason': reason} for title, _, reason in made.refused]}

    def refused(self, refusal):
        """A bundle that could not be made or renamed: its reason for the player, the detail in the log."""
        if refusal.detail and refusal.detail != refusal.reason:
            self.log(f'Bundle: {self.tr_en(refusal.reason)} ({refusal.detail})')
        return ValueError(self.tr(refusal.reason))

    # --- one already made ---------------------------------------------------------------------------------------------------
    def bundle_row(self, key):
        row = self.bundles.get(key)
        if row is None:
            raise ValueError(self.tr('game_missing'))
        return row

    @background
    def op_bundle_rename(self, key, name):
        """« Rename… » of a bundle: its file and the name it shows (bundle_files.rename)."""
        row = self.bundle_row(key)
        if self.game_running(row):
            raise ValueError(self.tr('bundle_busy'))
        try:
            with self.bundle_lock:
                path = bundle_files.rename(row, name, list(self.bundles.values()))
                self._look_for_bundles()
        except bundle.BundleRefused as refusal:
            raise self.refused(refusal) from refusal
        self.channel.event('games_changed')
        return {'key': os.path.normcase(os.path.abspath(path))}

    def op_bundle_delete_plan(self, keys):
        """« Delete bundle… »: what goes for each (bundle_files.removal), kept for `bundle_delete`."""
        from .game_removal import Refused
        rows = [self.bundle_row(key) for key in keys if key in self.bundles]
        if any(self.game_running(row) or bundle_files.is_open(row.data) for row in rows):
            raise ValueError(self.tr('bundle_busy'))
        everyone, going = list(self.bundles.values()), {row.key for row in rows}
        plans, refused = [], []
        for row in rows:
            try:
                plans.append(bundle_files.removal(row, self.output_folders(), [other for other in everyone if other.key not in going]))
            except Refused:
                refused.append(row.title)
        self.bundle_plans = plans
        return {'plans': [{'title': plan.game.title, 'files': [str(path) for path in plan.files]} for plan in plans],
                'trash': all(plan.trash for plan in plans), 'refused': refused}

    @background
    def op_bundle_delete(self):
        import subprocess
        from .game_removal import delete
        plans, self.bundle_plans = self.bundle_plans, []
        errors = []
        with self.bundle_lock:
            for done, plan in enumerate(plans):
                self.channel.event('deleting', done=done, total=len(plans))
                try:
                    if bundle_files.is_open(plan.game.data):
                        raise OSError(self.tr('bundle_busy'))
                    delete(plan, False)
                except (OSError, subprocess.SubprocessError) as error:
                    errors.append(f'{plan.game.title}: {error}')
            self._look_for_bundles()
        self.channel.event('games_changed')
        return {'done': len(plans) - len(errors), 'errors': errors}
