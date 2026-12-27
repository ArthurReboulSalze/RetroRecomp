"""Putting ROMs in the queue, without an interface: the files a drop or a folder gives, each one identified with its
existing export, and its readable title. Shared by the Tk window (gui_queue.py) and the bridge of the Rust interface
(ui_bridge.py)."""
from __future__ import annotations

import os
from pathlib import Path

from . import game_titles, report_folders
from .batch import BatchItem, identify_all, system_output
from .format_routing import group_lines, split_unread
from .publishing import is_pending
from .report_schema import fallback_summary
from .systems.registry import discover_games, folder_profiles, sheet_tracks
from .gui_common import PROFILES


# Shapes a dump can come in besides a machine's own extension (an archive, a raw dump, a Game Boy Color cartridge).
GENERIC_ROM_EXTENSIONS = ('.zip', '.bin', '.rom', '.gbc', '.sc')
# The queue's columns and the keys of their captions (None: « ROM », the same in every language).
QUEUE_CAPTIONS = (('title', 'game'), ('system', 'console'), ('video', 'video_timing'), ('size', None),
                  ('cover', 'cover'), ('status', 'conversion'))


def zipped_disc(path: Path) -> bool:
    """A ZIP holding a CUE sheet (disc_zip): read from its directory only; one it refuses is still a disc."""
    from .disc_zip import DiscZipError, sheet_in
    try:
        return sheet_in(path) is not None
    except DiscZipError:
        return True


def rom_patterns() -> str:
    """The ROM picker's filter: the generic shapes and every profile's own extensions, so a new machine is offered
    without touching this list (1.7.0 missed the Amiga's .lha this way)."""
    extensions = dict.fromkeys(GENERIC_ROM_EXTENSIONS)
    for profile in PROFILES:
        extensions.update(dict.fromkeys(getattr(profile, 'extensions', ()) or ()))
    return ' '.join('*' + extension for extension in extensions)



def conversion_log(result: dict, item) -> Path | None:
    """The conversion log of a queue row: the one its conversion in this window wrote, else the newest one of its title
    (game_logs: datas/logs/conversions); None when there is none."""
    from .game_logs import latest_conversion_log
    written = result.get('conversion_log')
    if written and Path(written).is_file():
        return Path(written)
    return latest_conversion_log(item.title) if item is not None and getattr(item, 'title', None) else None


def queue_key(item) -> tuple:
    """A queued row: its file and the game in it (docs/ARCHITECTURE.md, « Variants »); one game: the file alone, as before."""
    return (item.path, getattr(item, 'variant', ''))


def known_exports(inventory) -> dict:
    """The library index as one lookup, built once per scan: (machine, ROM SHA-256) -> the rows of that game (compiled_games.Game).
    Empty when the index is not loaded: a lookup then finds nothing, as before the index was asked."""
    found: dict = {}
    if inventory is None:
        return found
    try:
        with inventory.lock:
            games = list(inventory.games.values())
    except (AttributeError, TypeError):
        return found
    for game in games:
        found.setdefault((game.system, game.identity), []).append(game)
    return found


def export_result(item, export) -> tuple[dict, str]:
    """(result, status) of a queue row whose game is converted (`export`, report_folders.find_export): the figures of its report,
    or none when it has no report a conversion wrote: the level is then unknown, never standard."""
    target, report = export.executable, export.data
    pending = is_pending(target)
    result = dict(status='success', executable=str(target.resolve()), report=str(export.report or ''), pending_install=pending)
    try:
        summary = fallback_summary(report, lenient=True) if report is not None else None
    except (ValueError, KeyError, TypeError, AttributeError):
        summary = report = None                     # a report nothing can be read from says nothing
    if summary is None:
        row = export.row
        known = row is not None and not (row.reportless or row.rebuilt)
        result.update(video_standard=item.video_hint, interpreter_percent=None, from_library=True, level=row.level if known else '')
        if row is not None and row.missing_hardware:
            result['missing_hardware'] = list(row.missing_hardware)
        return result, 'pending_install' if pending else 'created'
    summary['video_standard'] = summary['video_standard'] or item.video_hint
    result.update(summary)
    if isinstance(report.get('route_verdict'), dict):
        result['route_verdict'] = report['route_verdict']
    if report.get('missing_hardware'):
        result['missing_hardware'] = report['missing_hardware']
    return result, ('pending_install' if pending else 'created_look' if 'route_verdict' in result else
                    'created_experimental' if report.get('status') == 'experimental' else 'created')


def prepare_item(item, set_aside, output, known=None, listing=None):
    """One identified game and its existing export, without Tk calls. Its report is looked for by the game's identity in its
    machine's folder (report_folders: any folder name, a title up to 1.15.3; `listing`, a report_folders.Listing, lists each
    machine's reports once per scan). `known` (known_exports): the library index, asked when the export is not found there (a
    player moved or sorted his executables)."""
    status = ('skipped' if item.skipped else 'unrecognized' if item.unknown
              else 'invalid' if item.error else 'waiting')
    prepared = {'item': item, 'status': status, 'result': None}
    if set_aside and item.system and not item.error:
        prepared['set_aside'] = set_aside   # the window says in one line why the menu's choice was set aside
    if item.error:
        return prepared
    # « Is this game converted » is asked in one place (report_folders.find_export): its machine's folder, then the library index.
    machine_folder = system_output(output, item.system)
    found = report_folders.find_export(machine_folder, item.sha256, listing=listing,
                                       rows=known.get((item.system, item.sha256), ()) if known else ())
    if found is None:
        found = same_game_export(item, machine_folder, listing)
        if found is not None:
            prepared['result'], prepared['status'] = export_result(item, found)
            prepared['result']['same_game_as'] = found.executable.name
            return prepared
    if found is not None:
        prepared['result'], prepared['status'] = export_result(item, found)
    return prepared


# The machines' readers of « the same game in another file », by the kind of media a profile declares (`media_kinds`), as
# batch._remembers reads its discs: the module's `same_game_export(item, machine_folder, listing)`. A WHDLoad install packed
# again has other archive bytes, so another identity, for the same game (amiga_same_game). A table here, not a profile
# method: a profile's module is hashed as code into its machine's game stamps, and a queue lookup must move no export.
SAME_GAME_READERS = {'whdload': 'amiga_same_game'}


def same_game_export(item, machine_folder, listing=None):
    """The export of the same game converted from another file (SAME_GAME_READERS), None for a machine without such a reader.
    The row then shows the game converted, as for its own file, and a batch leaves it out: the player converts it again by
    hand when wanted."""
    from importlib import import_module
    from .systems import get_profile
    try:
        kinds = getattr(get_profile(item.system), 'media_kinds', None) or ()
    except (KeyError, ValueError):
        return None
    for kind in kinds:
        if kind in SAME_GAME_READERS:
            try:
                return import_module('.' + SAME_GAME_READERS[kind], __package__).same_game_export(item, machine_folder, listing)
            except (OSError, ValueError):
                return None
    return None


def expand_paths(paths, tr, found=lambda count: None, cancel=None, notice=lambda key: None, suspects=None):
    """Files to queue from files, folders and disk sets, without Tk calls.
    A multi-disk X68000 game is one entry: its disks become one playlist. `suspects` (a list) receives, for each folder
    where a machine that takes folders recognised nothing, (its sentence, its name, the files queued from it)."""
    from .rom_sources import disk_sets
    files, logs = [], []
    unavailable = []
    def walk(entries):
        sets = disk_sets(entries)
        if sets.grouped > len(sets.claimed):              # a set a machine speaks of has its own line, below
            logs.append(tr('x68_sets_grouped', count=sets.grouped - len(sets.claimed)))
        for profile, title, count, left_out in sets.claimed:
            if not left_out:
                logs.append(tr(f'{profile}_set_queued', title=title, count=count))
            for number, name, why in left_out:
                logs.append(tr(f'{profile}_set_left_out', title=title, number=number, count=count, name=name, why=why))
        for title, missing, total in sets.incomplete:
            logs.append(tr('x68_set_incomplete', title=title,
                                missing=', '.join(map(str, missing)), total=total))
        # The tracks a sheet given with them names are that disc, as in a folder (registry.sheet_tracks): a player's 12 CD-i discs
        # dropped as their 121 files were 109 rows « Unknown console » besides the 12 discs (16 December 2026). A track given
        # without its sheet stays a row of its own.
        tracks = {os.path.normcase(os.path.normpath(track))
                  for track in sheet_tracks([Path(path) for path in sets.paths if not Path(path).is_dir()])}
        for path in sets.paths:
            if cancel is not None and cancel.is_set():
                return
            path = Path(path)
            if os.path.normcase(os.path.normpath(path)) in tracks:
                continue
            if path.is_dir():
                try:
                    # Game folders of a machine that takes folders, beside the files (never walked again); the
                    # files inside such a folder are the game's data and are not queued as cartridges.
                    before = len(unavailable)
                    roms, games = discover_games(path, unavailable, notice)
                    # The files of a format no machine reads are said once per format with their number, never one row each.
                    roms, skipped = split_unread(roms)
                    logs.extend(group_lines(skipped, tr))
                    if not roms and not games and not skipped and len(unavailable) == before:
                        logs.append(tr('import_folder_empty', folder=path.name or str(path)))
                    for profile in folder_profiles():
                        for game in games:
                            aside = getattr(profile, 'files_set_aside', lambda folder: [])(Path(game))
                            if aside:
                                logs.append(tr('adventure_data_kept', folder=Path(game).name,
                                                    names=', '.join(aside[:4]) + (', ...' if len(aside) > 4 else '')))
                        if suspects is not None and roms and not games and len(unavailable) == before:
                            note = getattr(profile, 'unrecognised_note', lambda folder: '')(path)
                            if note:
                                suspects.append((note, path.name or str(path), list(roms)))
                    walk(roms)
                except OSError:
                    logs.append(tr('drop_unreadable'))
                    continue
                files.extend(games)
                found(len(files))
                continue
            if path.suffix.casefold() in ('.7z', '.rar'):
                logs.append(tr('archive_unopened', name=path.name))
            for profile in folder_profiles():
                getattr(profile, 'look_ahead', lambda path, notice: None)(path, notice)
            files.append(path)
            found(len(files))
    walk(list(paths))
    # A machine whose folder discovery cannot run yet (no build tools): say so once, never a traceback.
    logs.extend(tr(key) for key in dict.fromkeys(exc.key for exc in unavailable))
    return files, logs


def prepare_path(path, mode, output, retitle, known=None, listing=None):
    """Identify one ROM and read its existing export, without Tk calls. A file that holds several games (an Amiga archive
    of two installs: `batch.identify_all`) gives one row per game: the first here, the others in `also` (`_prepared_rows`)."""
    set_aside = None
    try:
        items = identify_all(path, None if mode == 'auto' else mode)
        if len(items) == 1 and items[0].skipped:
            # The console menu settles only a file nothing recognises (a dump without a header): a cartridge
            # recognised as another machine's is converted for that machine, never refused for the menu (Arthur,
            # 13 Nov 2026). The item keeps no choice, so the check before conversion reads it as Automatic.
            set_aside, items = mode, identify_all(path, None)
    except Exception as exc:        # a reader that fails is one row in error, never a scan that stops in silence
        items = [BatchItem(Path(path), Path(path).stem, error=f'{type(exc).__name__}: {exc}',
                           selected_system='' if mode == 'auto' else mode)]
    prepared = prepare_item(items[0], set_aside, output, known, listing)
    if len(items) > 1:
        prepared['also'] = [prepare_item(item, set_aside, output, known, listing) for item in items[1:]]
    for row in [prepared, *prepared.get('also', ())]:
        # gui_titles: from the cache only, never a request (a row in error is left as it is; one game of several too).
        if not row['item'].error:
            retitle(row['item'], row['result'] is not None)
    return prepared


def prepare_cached(saved, output, retitle, known=None, listing=None):
    """The games of a file as the saved queue read them (queue_state, `ident`), without opening the file: the same prepared shape as
    `prepare_path`, its export still looked for in the machine's report folder (a lookup in `listing`, not a read of the ROM). The
    games come in the order saved; a game whose title was never looked for is retitled from what is known, as after a reading."""
    items = []
    for row in saved:
        ident = row['ident']
        items.append(BatchItem(Path(row['path']), ident['title'], ident['system'], ident['sha256'], size=ident['size'],
                               video_hint=ident['video_hint'], selected_system=ident['selected_system'] or row['system'],
                               variant=row['variant'], file_title=ident['file_title'], title_checked=ident['title_checked'],
                               error=ident['error'], refusal=ident['refusal'], unknown=ident['unknown'], skipped=ident['skipped']))
    prepared = prepare_item(items[0], None, output, known, listing)
    if len(items) > 1:
        prepared['also'] = [prepare_item(item, None, output, known, listing) for item in items[1:]]
    for row in prepared_rows(prepared):
        if not row['item'].title_checked:
            retitle(row['item'], row['result'] is not None)
    return prepared


def prepared_rows(prepared) -> list:
    """The rows one prepared file gives: itself, then the other games it holds (`prepare_path`)."""
    return [prepared, *prepared.get('also', ())]


def slow_to_read(paths) -> bool:
    """A scan that must run in a worker: a folder, many files, or a file whose reading is slow (a CHD, a zipped disc, a
    machine that says so)."""
    paths = [Path(path) for path in paths]
    slow = any(getattr(profile, 'slow_to_identify', lambda path: False)(path)
               for profile in folder_profiles() for path in paths[:8])
    # A CHD is read through the converter's reader, built at its first use under the shared-setup lock, which a paused
    # conversion may hold: never on the window's thread, always on the scan's worker (the Pause's fourth review, N1).
    slow = slow or any(path.suffix.lower() == '.chd' for path in paths)
    # A zipped disc is unpacked before it is recognised (disc_zip): never on the window's thread either.
    slow = slow or any(path.suffix.lower() == '.zip' and zipped_disc(path) for path in paths)
    return len(paths) > 8 or slow or any(path.is_dir() for path in paths)


def readable_title(item: BatchItem, has_export: bool) -> None:
    """Retitle one identified item from what is already known (the cache, the media): never a request. Safe in a worker.
    One game of a file that holds several keeps its own name (docs/ARCHITECTURE.md, « Variants »): the lookup reads the
    whole file and would give all its games one name."""
    if (has_export or item.error or item.skipped or item.unknown or not item.system or not item.sha256
            or getattr(item, 'variant', '')):
        return
    item.title_checked = True
    try:
        found = game_titles.readable_title(item.system, item.path, item.sha256)
    except (OSError, ValueError, KeyError):
        return
    if found is not None and found.text and found.text != item.title:
        item.file_title = item.title
        item.title = found.text
