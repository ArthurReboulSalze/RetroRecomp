"""A reconversion of Compiled Games on the running line, without an interface: one task per game (ReconvertSide) and the
rebuilt report it retires. Shared by the Tk window (gui_collection.py) and the bridge of the Rust interface
(ui_bridge_games.py); `window` is whichever of the two hosts the line."""
from __future__ import annotations

from pathlib import Path
import threading

from .batch import MEASURED, identify
from . import machine_cores, one_version, player_copies, recovered, rom_from_export, take_back_marks
from .i18n import SaidError, english_of, log_text
from .systems import get_profile


def reconvert_options(preferences: dict, level=None):
    """(options, use_shared, per_console) of a reconversion from the window's preferences: always rebuilt, but only the
    player shell when nothing else changed; "Go further" (`level`) runs a discovery at that level, whatever the console's
    setting. The compression option is set for the games this reconversion publishes."""
    from .gui_common import run_options
    from .packing import set_compression
    set_compression(preferences.get('compress_games', True))
    use_shared = preferences.get('use_shared_base', False)
    # Games converted at once per console (the line's limit), as in the queue.
    per_console = preferences.get('console_jobs') or {}
    options = run_options(preferences)
    options.pop('overwrite', None)
    options['force'] = True
    options['rediscover'] = False
    if level:
        options['scan_level'] = level
        options['rediscover'] = True
    return options, use_shared, per_console


def retire_rebuilt(game, written: Path) -> bool:
    """After a reconversion: the report the scan rebuilt for this executable (compiled_games.rebuild_report) leaves once the
    conversion wrote its own in another folder, so that one report names the game. Only a rebuilt report that still names
    this executable and dump goes."""
    import shutil
    from .compiled_games import read_json
    if not game.rebuilt or not game.report:
        return False
    old = Path(game.report)
    try:
        data = read_json(old)
        if (old.parent == written.parent or not data.get('rebuilt') or data.get('executable') != Path(game.executable).name
                or (data.get('rom') or {}).get('sha256') != game.identity
                or old.parent.parent != Path(game.executable).parent / 'datas' / 'reports'):
            return False
        shutil.rmtree(old.parent)
        return True
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def keep_original_source(report_path: Path, source: str, original: dict | None = None, *, scratch=None) -> None:
    """A report of an original read back from the export names the player's own file, not the scratch copy that is gone, with
    the name, size and format the earlier report recorded (`original`, its `rom`). With `scratch`, only a report that names a
    file under it is touched: a conversion that failed late has written one and published nothing."""
    from .compiled_games import read_json
    from .library import atomic_json
    try:
        data = read_json(report_path)
        if scratch is not None and not (recovered.under(data.get('source_rom'), scratch)
                                        or recovered.under((data.get('rom') or {}).get('path'), scratch)):
            return
        source = source or str((original or {}).get('path') or '')     # CD reports name it in `rom` alone
        data['source_rom'] = source
        rom = data.get('rom')
        if isinstance(rom, dict):
            rom.update({key: (original or {})[key] for key in ('name', 'size', 'format', 'file', 'bytes', 'member', 'members', 'alternatives') if key in (original or {})})
            if 'path' in rom:
                rom['path'] = source
        atomic_json(report_path, data)
    except (OSError, ValueError, TypeError):
        pass                    # the next search skips the missing path anyway


class Untouched:
    """The published game and its report before a reconversion from the export: a failed one leaves both as they were. The executable is replaced
    only by a conversion that succeeded (batch); a conversion that fails late may have written its report, which is put back."""

    def __init__(self, game):
        self.report = Path(game.report) if game.report else None
        try:
            self.before = self.report.read_bytes() if self.report is not None else None
        except OSError:
            self.before = None

    def restore(self) -> None:
        if self.report is None or self.before is None:
            return
        try:
            if self.report.read_bytes() != self.before:
                self.report.write_bytes(self.before)
        except OSError:
            try:
                self.report.parent.mkdir(parents=True, exist_ok=True)
                self.report.write_bytes(self.before)
            except OSError:
                pass


class CoreRefused(SaidError):
    """« Reconvert with… » asked for a core that cannot make this game: nothing of it is read again nor touched."""


class ReconvertSide:
    """The reconversions of a running line: one task per game (the conversion of 1.10.0's begin_reconvert, unchanged),
    their counts, results and shared paths. The shared base is asked once per reconversion asked, by its first task."""

    def __init__(self, window, line):
        self.window, self.line = window, line
        self.counts = {'success': 0, 'failed': 0}
        self.errors, self.results, self.shared = [], [], {}
        self.replaced = set()                   # the games other ones of this run replaced (one_version), by their place
        self.copies = player_copies.Asked()     # the player's copies its cards showed, and the answers
        self.lock = threading.Lock()

    def tasks(self, chosen, options, jobs, per_console, use_shared, core=None):
        """(console, keys, work) for the line: one cartridge never converts twice at once (its identity is the key). `core`: « Reconvert with… »,
        the id of the core these games are made with, whatever the options say."""
        window = self.window
        if core is not None:
            from .machine_cores import choose
            for system in dict.fromkeys(game.system for game, _ in chosen):
                options = choose(options, system, core)
        copies, copies_once = {}, threading.Lock()

        def copies_of(game):
            """The player's copies beside this game's exe that the library lists (the card's own join them: _convert_in_budget)."""
            with copies_once:
                if not copies:
                    from .player_copies import beside
                    copies.update(beside([game for game, _ in chosen], window.compiled_inventory.snapshot(), read=False)[0])
            return [copy['path'] for copy in copies.get(game.key, ())]

        def version_of(game, item):
            """What this reconversion replaces when the player named a core (one_version), and the other exes of the same dump."""
            profile, folder = get_profile(item.system), Path(game.executable).parent
            from . import report_folders, same_game
            # what a stopped conversion of this very game left to do, whatever core is asked
            unfinished = report_folders.read_report(game.report) if game.report and machine_cores.cores(profile.id) else None
            ended = (one_version.resume_before(profile, item, Path(game.report), unfinished, lambda text: window.messages.put(('log', text)),
                                               getattr(window, 'earlier_in_use', None))
                     if unfinished and unfinished.get(one_version.REPLACES) else [])
            if one_version.named_core(profile.id, options) is None:
                return {'version': None, 'others': (), 'ended': ended}
            version = one_version.of(profile, item, options, report_folders.entries_of(folder, item.sha256))
            if same_game.has_reader(profile):
                from .batch import read_source
                version.reading = read_source(profile, item.path, item.variant)
                version.look(version.reading, folder,
                             one_version.reports_of_others(window.compiled_inventory, game, version.core))
            others = one_version.same_dump(window.compiled_inventory.snapshot(), game, {each.key for each, _ in chosen})
            return {'version': version, 'ended': ended, 'others': [path for path in others if version.other(path) is not None]}
        prepared, once = {}, threading.Lock()

        def shared_paths():
            # Like a batch from the queue: the shared base's paths first.
            with once:
                if 'paths' not in prepared:
                    from .rom_patch import patched_identities
                    patched = patched_identities()      # a copy the player patched asks the shared base for nothing
                    keys = window.shared_rom_keys(
                        [(game.system, game.identity, None if isinstance(source, rom_from_export.Embedded) else source)
                         for game, source in chosen
                         if not (isinstance(source, rom_from_export.Embedded) and f'{game.system}:{game.identity}' in patched)],
                        options)
                    prepared['paths'] = window.prepare_shared_paths(keys, use_shared)
                    window.share_source(self.line, use_shared, keys, {game.system for game, _ in chosen})
                    with self.lock:
                        self.shared.update(prepared['paths'])
                return prepared['paths']

        def convert(pair):
            from .queue_state import console_jobs
            from .batch import _convert_in_budget, _embedded_export_identity, reported_owner, newer_export
            from .freshness import digest
            from .compiled_games import game_from_report, refresh, read_json
            game,source = pair
            if window.cancel.is_set():return None
            if game.key in self.replaced:           # the same game from another file, made with the named core just now
                window.messages.put(('log', f'{game.title}: another game of this reconversion replaced it: it is not made again.'))
                return None
            # Made by a later converter (its machine unknown here): refused before its ROM is even read back.
            exe = Path(game.executable)
            if newer_export(exe.parent, game.identity, [exe]):
                raise ValueError(f"{game.title}: {window.tr('newer_export')}")
            import tempfile
            with tempfile.TemporaryDirectory(prefix='rr-bios-', ignore_cleanup_errors=True) as firmware_folder:
                return convert_with(game, source, firmware(game, firmware_folder))

        def firmware(game, folder):
            """The options of this game's conversion: an empty or missing firmware option given the firmware its export holds (firmware_back),
            for this conversion only. What cannot be proved is said; the free replacement is then used, as with an empty option."""
            from . import firmware_back
            from .bios_tree import replaceable
            from .compiled_games import read_json
            try:
                report = read_json(game.report) if game.report else {}
            except (OSError, ValueError):
                report = {}
            free = (getattr(window, 'saved', None) or {}).get('bios_free') or ()
            from .bios_choice import own_of_export
            asked = own_of_export(game, options)
            found = firmware_back.complete(game, asked, folder, free if isinstance(free, (list, tuple, set)) else (), report)
            for name in [name for name in asked if asked[name] != options.get(name) and not found.options.get(name)]:
                found.options[name] = options[name]             # not taken back: the batch leaves the game and says how to choose
            labels = {key.name: key.label for key in get_profile(game.system).option_keys}
            for name in found.taken:
                window.messages.put(('log', window.tr_en('firmware_from_export', title=game.title, firmware=window.tr_en(labels.get(name) or name))))
            for name in found.unproved:
                if replaceable(name):
                    window.messages.put(('log', window.tr_en('firmware_free_replacement', title=game.title,
                                                             firmware=window.tr_en(labels.get(name) or name))))
            return found.options

        def convert_with(game, source, firmware_options):
            if not isinstance(source, rom_from_export.Embedded):
                result = convert_from(game, source, firmware_options=firmware_options)
                if result['status'] in ('success', 'current'):
                    take_back_marks.clear(game.system, game.identity)       # its export may be asked again
                    (getattr(window, 'take_back_failed', None) or set()).discard((game.system, game.identity))
                return result
            import tempfile
            kept = Untouched(game)

            def ask_for_the_original():
                """Any failure of a reconversion from the export: the published game and its report as they were, the original asked for now and
                at every reconversion until one of the game succeeds (take_back_marks)."""
                kept.restore()
                take_back_marks.mark(game.system, game.identity)
                failed = getattr(window, 'take_back_failed', None)
                if failed is not None:
                    failed.add((game.system, game.identity))
                window.messages.put(('log', window.tr_en('rom_export_retry', title=game.title)))
                ask = getattr(window, 'ask_original', None)
                if ask is not None:
                    ask(game, window.tr('rom_export_retry', title=game.title), core, options.get('scan_level'))       # « Go further »'s level (reconvert_options)
            with tempfile.TemporaryDirectory(prefix='rr-rom-', ignore_cleanup_errors=True) as folder:
                try:
                    try:
                        taken = rom_from_export.write(game, folder)
                    except rom_from_export.CannotGiveBack as why:
                        raise SaidError(window.tr(why.key, title=game.title, **why.values),
                                        window.tr_en(why.key, title=game.title, **why.values)) from None
                    if taken is None:
                        raise SaidError(window.tr('rom_export_none', title=game.title), window.tr_en('rom_export_none', title=game.title))
                    if window.cancel.is_set():
                        return None
                    window.messages.put(('log', window.tr_en('rom_from_export', title=game.title)))
                    result = convert_from(game, taken, scratch=folder, firmware_options=firmware_options)
                except CoreRefused:
                    raise                   # its original is good: nothing to ask for
                except Exception:
                    if not window.cancel.is_set():
                        ask_for_the_original()
                    raise
                finally:
                    recovered.forget(folder)
            if result is not None and result['status'] not in ('success', 'current', 'skipped', MEASURED) and not window.cancel.is_set():
                ask_for_the_original()
            elif result is not None and result['status'] == MEASURED:
                kept.restore()
            return result

        def convert_from(game, source, scratch=None, firmware_options=None):
            from .queue_state import console_jobs
            from .batch import _convert_in_budget, _embedded_export_identity, reported_owner
            from .freshness import digest
            from .compiled_games import game_from_report, refresh, read_json
            shared = shared_paths()
            item = identify(source,game.system,identity=game.identity)
            if item.error or item.sha256 != game.identity:
                raise ValueError(window.tr('source_mismatch',title=game.title))
            if core is not None:
                # asked for this core: another one in its place would make the game again for nothing (machine_cores.for_game)
                from .machine_cores import named, refusal, short_name
                asked_core = named(game.system, core)
                if refusal(asked_core, game.system, source, item.variant):
                    words = {'title': game.title, 'core': short_name(asked_core)}
                    raise CoreRefused(window.tr('core_change_refused', **words), window.tr_en('core_change_refused', **words))
            # An original read back from the export lives only for this conversion: the game keeps its own source.
            kept_source = game.source if scratch else str(source.resolve())
            game.source = kept_source
            window.compiled_inventory.remember(game)
            window.compiled_inventory.save()
            from .game_details import Cards
            item.cover=Cards().override(game)
            target = Path(game.executable)
            report = read_json(game.report) if game.report else {}
            # Old exports carry neither a receipt nor a marker: accept the
            # reports beside them, as a conversion from the queue does.
            if target.is_file() and not (report.get('export_receipt',{}).get('sha256') == digest(target)
                or _embedded_export_identity(target)==game.identity
                or reported_owner(target,game.identity)):
                raise ValueError(window.tr('game_unverified'))
            item.title = game.title
            # The standard the player forced before, never the one Auto picked (that made every reconverted game
            # « forced NTSC »: Arthur's Contra against an Auto export, 7 Dec 2026).
            from .simulation_identity import forced_in
            forced = forced_in(report)
            # « Reconvert in NTSC » from the multiplayer room: this game takes the host's standard (None: Auto), once
            asked = getattr(window, 'reconvert_standard', None) or {}
            if game.identity in asked:
                forced = asked.pop(game.identity)
            if forced in get_profile(item.system).video_modes:item.standard_override = forced
            # The game's own report folder, whatever its name: the one its row was read from, else found by its identity.
            from .report_folders import folder_for, reports_folder
            own = Path(game.report).parent if game.report else None
            folder = own if own is not None and own.parent == reports_folder(target.parent) else folder_for(
                target.parent, item.sha256, executable=target.name, fallback=item.key)
            folder.mkdir(parents=True,exist_ok=True)
            games_at_once=console_jobs(jobs,per_console,game.system)
            if (also := getattr(window, 'android_also', None)) is not None:
                also(item)                          # its Android version, when there is one, never falls behind it
            replaceable = version_of(game, item)
            try:
                result = _convert_in_budget(games_at_once,0,item,len(chosen),get_profile(item.system),target.parent,
                    folder,target,[],lambda text:window.messages.put(('log',text)),
                    {**(options if firmware_options is None else firmware_options),'gb_parallel_games':games_at_once,'ng_parallel_games':games_at_once,'shared_paths':shared},
                    copies=list(dict.fromkeys([*copies_of(game), *map(str, replaceable['others'])])), asked=self.copies,
                    in_use=getattr(window, 'earlier_in_use', None),
                    **({'version': replaceable['version']} if replaceable['version'] is not None else {}))
            finally:
                if scratch:             # published or not, no report keeps the scratch copy as the player's source
                    keep_original_source(folder/'conversion-report.json', kept_source, report.get('rom'), scratch=scratch)
            one_version.add_rows(result, replaceable['ended'])
            with self.lock:
                self.replaced.update(player_copies.place(row['path']) for row in result.get('versions_replaced') or ())
                self.results.append({**result,'system':item.system,'sha256':item.sha256})
            window.messages.put(('reconverted',game.system,game.identity,result['status'],result.get('message','')))
            if result['status'] in ('success','current'):
                if scratch:
                    keep_original_source(Path(result['report']), kept_source, report.get('rom'))
                retire_rebuilt(game, Path(result['report']))
                game = game_from_report(Path(result['report']),target.parent,source=kept_source)
                one_version.enlist(window.compiled_inventory, result, refresh(game,{}), one_version.memory_of(window, result))
                player_copies.forget(window.compiled_inventory, result)
                window.note_conversion(result, game)
                if window.saved.get('write_gamelist', True) is not False:
                    window.write_gamelists([game])
                window.place_folder_icons(game, window.saved)
            return result

        def work(pair):
            try:
                result = convert(pair)
                if result is None:return
                with self.lock:
                    if result['status'] == MEASURED:        # no game to publish, and none that failed: its sentence is the news
                        self.errors.append(result.get('message', ''))
                        return
                    self.counts['success' if result['status'] in ('success','current') else 'failed'] += 1
                    if result['status']=='error':self.errors.append(result.get('message',''))
            except Exception as exc:
                with self.lock:
                    self.counts['failed'] += 1
                    self.errors.append(str(exc))
                window.messages.put(('log',english_of(exc)))
                window.messages.put(('reconverted',pair[0].system,pair[0].identity,'error',str(exc)))

        return [(game.system, (('id', game.system, game.identity),), lambda pair=(game, source): work(pair))
                for game, source in chosen]

    def finish(self):
        """At the line's end: the inventory saved, the shared paths that broke a game set aside, the counts."""
        window = self.window
        try:
            window.compiled_inventory.save()
        except Exception as exc:
            self.counts['failed'] += 1
            self.errors.append(str(exc))
            window.messages.put(('log',english_of(exc)))
        window.forget_rejected_shared(self.shared, self.results)
        counts = dict(self.counts)
        if self.errors:            # one status line: the first line of each, in the player's language
            counts['detail'] = ' · '.join(log_text(error, window.language).strip().split('\n')[0] for error in self.errors[:2])
        return counts
