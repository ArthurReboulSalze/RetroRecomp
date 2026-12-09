"""The collection of converted games: its view, new paths, going deeper and reconverting."""
from __future__ import annotations

from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import core_budget
from .batch import identify
from .packing import set_compression
from .paths import APP_NAME, save_preferences
from .systems import get_profile
from .themes import PALETTE as COLORS
from .dialogs import center_dialog
from .gui_common import INTERFACE_PREFERENCES
from .tooltips import Tooltip
from . import tk_later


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


class CollectionMixin:
    """The collection of converted games: its view, new paths, going deeper and reconverting."""

    def offer_compiled(self, rows):
        """Ask once whether games already compiled in the output folder stay in
        the list for a reconversion; otherwise leave them out, so the user
        need not sort a mixed folder by hand. Nothing is asked before the
        window shows (ROMs given on the command line)."""
        rows = [row for row in rows if self.table.exists(row)]
        if not rows or not self.app.winfo_viewable():
            return
        examples = ', '.join(self.items[row].title for row in rows[:3]) + ('…' if len(rows) > 3 else '')
        if self.confirm_compiled(len(rows), examples):
            return
        for row in rows:
            self.table.delete(row)
            self.items.pop(row, None)
            self.results.pop(row, None)
            self.row_status.pop(row, None)
        self.count.set(f'{len(self.items)} ROM' + ('s' if len(self.items) != 1 else ''))
        self.messages.put(('log', self.tr('already_compiled_left_out', count=len(rows))))
        self.selection_changed()

    def confirm_compiled(self, count, examples):
        return messagebox.askyesno(APP_NAME, self.tr('already_compiled', count=count, examples=examples),
                                   default='no', parent=self.app)

    def new_paths_button(self, parent):
        """The New paths button: a picture only, with a red dot while some games have new paths; its hint carries the
        count. It opens the list of those games (new_paths_dialog) rather than reconverting them at once."""
        button = ttk.Button(parent, command=self.choose_new_paths, style='Toolbar.TButton')
        self.decorate_button(button, 'new_paths')
        button.configure(compound='image')
        self.tooltips.append(Tooltip(button, lambda: self.tr('recompile_new_paths', count=self.new_paths_count)
                                     + '\n' + self.tr('tip_recompile_new_paths')))
        self.new_paths_buttons.append(button)
        self.update_new_paths()
        return button

    def games_with_new_paths(self, shared_only=False):
        """Games whose saved gameplay hints are newer than their conversion."""
        from .platforms import target_id
        from .knowledge_build import SYSTEMS as SHARED
        return [game for game in self.compiled_inventory.snapshot()
                if game.status == 'new_hints' and game.target in ('', target_id())
                and (not shared_only or game.system in SHARED)]

    def update_new_paths(self):
        count = self.new_paths_count = len(self.games_with_new_paths())
        for button in getattr(self, 'new_paths_buttons', []):
            if button.winfo_exists():
                # The text stays set on the widget (it names the button for the screen reader); the count is in the
                # hint, and a red dot says that there is something.
                button.configure(text=self.tr('recompile_new_paths', count=count),
                                 state='normal' if count and not self.busy and not self.updating else 'disabled')
                self.badge_button(button, 'new_paths', count > 0)

    def quiet_refresh_collection(self, games=None, every=0):
        """Re-read only collection rows whose files changed, in the background;
        Scan games stays available for new folders and moved games."""
        if (self.collection_refreshing or self.busy or self.updating
                or time.monotonic() - self.collection_refreshed_at < every):
            return
        self.collection_refreshing, self.collection_refreshed_at = True, time.monotonic()
        preferences = self.preferences()
        def worker():
            from .compiled_games import refresh_changed
            try:changed = refresh_changed(self.compiled_inventory, preferences, games)
            except Exception:changed = 0
            self.messages.put(('collection_quiet', changed))
        threading.Thread(target=worker, daemon=True).start()

    def choose_new_paths(self):
        """The New paths button: the games concerned are listed, all ticked, and only the ticked ones are reconverted
        (recompile_new_paths). The closing card and the leaderboard call recompile_new_paths with the games they chose
        themselves and do not come through here."""
        if self.busy or self.updating:return
        games = self.games_with_new_paths()
        if not games:return
        chosen = self.new_paths_dialog(games)
        if chosen:self.recompile_new_paths(chosen)

    def new_paths_dialog(self, games):
        """A modal list of `games`, one tick box each (all ticked); Reconvert returns the ticked games, Cancel (or
        closing the window, or Escape) returns none. The list scrolls when there are many games."""
        background = COLORS['background']
        window = tk.Toplevel(self.app)
        window.withdraw()
        window.title(APP_NAME + ' - ' + self.tr('recompile_new_paths', count=len(games)))
        window.configure(bg=background)
        window.transient(self.app)
        chosen = []
        checks = [(game, tk.BooleanVar(master=window, value=True)) for game in games]
        body = tk.Frame(window, bg=background, padx=18, pady=14, highlightthickness=1,
                        highlightbackground=COLORS['gold'])
        body.pack(fill='both', expand=True)
        tk.Label(body, text=self.tr('new_paths_question'), bg=background, fg=COLORS['text'], font=(self.ui_font, 10),
                 wraplength=460, justify='left').pack(anchor='w')
        frame = tk.Frame(body, bg=COLORS['field'], highlightthickness=1, highlightbackground=COLORS['subtle_border'])
        frame.pack(fill='both', expand=True, pady=(12, 0))
        canvas = tk.Canvas(frame, bg=COLORS['field'], highlightthickness=0, borderwidth=0, width=460)
        rows = tk.Frame(canvas, bg=COLORS['field'])
        canvas.create_window(0, 0, window=rows, anchor='nw', tags='rows')
        for game, ticked in checks:
            row = tk.Frame(rows, bg=COLORS['field'])
            row.pack(fill='x', padx=(8, 12), pady=1)
            ttk.Checkbutton(row, text=game.title, variable=ticked, style='NewPaths.TCheckbutton').pack(side='left')
            tk.Label(row, text=get_profile(game.system).name if game.system else '', bg=COLORS['field'],
                     fg=COLORS['muted'], font=(self.ui_font, 9)).pack(side='right', padx=(18, 0))
        window.update_idletasks()
        # Up to eight rows show at once; more scroll, with the wheel or the bar.
        full = rows.winfo_reqheight()
        shown = min(full, 8 * (full // len(checks)))
        canvas.configure(height=shown, scrollregion=(0, 0, rows.winfo_reqwidth(), full))
        canvas.pack(side='left', fill='both', expand=True)
        if full > shown:
            bar = ttk.Scrollbar(frame, orient='vertical', command=canvas.yview)
            canvas.configure(yscrollcommand=bar.set)
            bar.pack(side='right', fill='y')
            def wheel(event):
                canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
            for widget in (canvas, rows, *rows.winfo_children()):
                widget.bind('<MouseWheel>', wheel)
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure('rows', width=event.width))
        buttons = tk.Frame(body, bg=background)
        buttons.pack(fill='x', pady=(16, 0))
        def reconvert():
            chosen.extend(game for game, ticked in checks if ticked.get())
            window.destroy()
        ttk.Button(buttons, text=self.tr('knowledge_cancel'), command=window.destroy).pack(side='right')
        go = ttk.Button(buttons, text=self.tr('reconvert'), command=reconvert, style='Primary.TButton')
        go.pack(side='right', padx=(0, 8))
        def ticks_changed(*_):
            go.configure(state='normal' if any(ticked.get() for _, ticked in checks) else 'disabled')
        for _, ticked in checks:
            tk_later.follow(window, ticked, ticks_changed)
        window.bind('<Escape>', lambda event: window.destroy())
        window.update_idletasks()
        center_dialog(window, self.app, window.winfo_reqwidth(), window.winfo_reqheight(), measured=True)
        window.deiconify()
        window.grab_set()
        go.focus_set()
        self.app.wait_window(window)
        return chosen

    def recompile_new_paths(self, games=None):
        """Reconvert only the games with new paths (upgrading when nothing else
        changed); games whose ROM cannot be found are left for later."""
        if self.busy or self.updating:return
        games = self.games_with_new_paths() if games is None else games
        if not games:return
        if not self.collection_visible:self.toggle_compiled_games()
        self.reconvert_games(games, skip_missing=True)

    def show_library(self):
        if self.library_view is not None and self.library_view.panel.winfo_exists():
            self.library_view.panel.lift()
            return
        from .memory_view import MemoryView
        self.library_view = MemoryView(self)
        self.library_panels.append(self.library_view.panel)

    def toggle_compiled_games(self):
        if getattr(self, 'front_end_visible', False):
            self.leave_front_end(then='queue')
        if self.options_panel is not None and self.options_panel.winfo_exists():
            self.close_options()
            if self.options_panel is not None:
                return
        self.ensure_compiled_view()
        self.collection_visible = not self.collection_visible
        if self.collection_visible:
            for widget in self.compiler_widgets:widget.grid_remove()
            self.queue_actions_show(False)
            self.count_label.pack_forget()
            self.collection_actions.pack(side='left', padx=(12, 0), after=self.compiled_button)
            self.body_rows_queue()
            self.compiled_view.grid(row=1,column=0,rowspan=7,sticky='nsew')
            self.compiled_view.render()
            # Games played or converted elsewhere: re-read only what changed, at most every 20 s as on focus (a refresh
            # runs over every game in a worker; opened again and again, the list waited for it, 27 November 2026).
            tk_later.later(self.compiled_view, 'idle', lambda: self.compiled_view.quiet_refresh(every=20))
        else:
            self.compiled_view.grid_remove()
            self.body_rows_queue()
            for widget in self.compiler_widgets:widget.grid()
            self.collection_actions.pack_forget()
            self.queue_actions_show(True)
            self.place_count_label()
        self.update_compiled_button()
        self.queue_background(self.body)

    def update_compiled_button(self):
        """The switch shows only a picture, so it never changes size; its caption, where a click leads (Compiled Games from
        the queue, the queue from Compiled Games), stays set on the button (the
        screen reader reads it) and starts its hint. Its one picture, in the theme's accent, is where a click leads: a game ready
        to play in the queue (it leads to Compiled Games), a cartridge in Compiled Games (it leads back; Arthur, 29 Nov 2026,
        smooth), on its dark dashed toggle (gui_drawing: Compiled.Toolbar)."""
        variant = 'queue' if self.collection_visible else 'games'
        key = ('switch', variant)
        if key not in self.button_images:
            from .gui_icons import switch_picture
            self.button_images[key] = (switch_picture(self.app, variant), switch_picture(self.app, variant, greyed=True))
        normal, disabled = self.button_images[key]
        self.compiled_button.configure(image=(normal, 'disabled', disabled), compound='image',
                                       text=self.tr('conversion_queue' if self.collection_visible else 'compiled_games'))

    def go_deeper(self, games, level):
        """Compiled Games' "Go further": convert again with a discovery at the
        Extended or Thorough level (a full discovery, not a quick check). The
        level travels with this reconversion only (to begin_reconvert): one that
        stops early never leaves it to the next ordinary reconversion."""
        self.reconvert_games(games, level=level)

    def reconvert_games(self, games, level=None, skip_missing=False):
        """Find the games' ROMs off Tk, then reconvert them (begin_reconvert).
        `level`: "Go further"'s scan level; `skip_missing`: games whose ROM is
        not found wait for later instead of asking for it (new paths). While a
        conversion line runs, they join it (live_queue.py) instead of being refused."""
        if not games or not self.can_reconvert():return
        joining = self.busy
        if not joining and not self.ensure_build_tools(lambda: self.reconvert_games(games, level, skip_missing)):return
        from .platforms import target_id
        for game in games:
            if game.target and game.target != target_id():
                messagebox.showinfo(APP_NAME,self.tr('game_other_platform'))
                return
        options=self.preferences()
        from .compiled_games import Game
        known=[*self.compiled_inventory.snapshot(),*(Game('',i.system,i.sha256,i.title,source=str(i.path))
               for i in self.items.values() if i.system and i.sha256)]
        self.lookup_begin(fresh=not joining)
        self.collection_status(self.tr('rom_searching'), spin=True)
        def worker():
            from .rom_sources import RomSources
            try:pairs=RomSources().resolve(games,options,known=known,cancel=self.cancel)
            except Exception:pairs=[(game,None) for game in games]
            self.messages.put(('sources_ready',pairs,level,skip_missing))
        threading.Thread(target=worker,daemon=True).start()

    def collection_status(self, text=None, spin=None):
        """Compiled Games' status line and spinner, when that view exists: a reconversion asked from the front-end of a
        window that opened on it has none yet (1.11.1: the lookup then stopped there and left the window locked)."""
        view = self.compiled_view
        if view is None:
            return
        if spin is True:
            view.progress.start(15)
        elif spin is False:
            view.progress.stop()
        if text is not None:
            view.status.set(text)

    def lookup_begin(self, fresh=True):
        """A ROM lookup of a reconversion starts. Idle, it holds the window as before (`busy`, a fresh cancel); while a
        line runs, it only marks itself (`looking_up`, one at a time): the line's Stop stays as it is."""
        if getattr(self, 'line', None) is not None:
            self.looking_up = True
            return
        self.busy = True
        if fresh:
            self.cancel.clear()
        self.set_controls(False)

    def lookup_end(self):
        """The ROM lookup ended: the window unlocks unless a line still runs (it unlocks at its own end)."""
        self.looking_up = False
        self.collection_status(spin=False)
        if getattr(self, 'line', None) is None:
            self.busy = False
            self.set_controls(True)
            self.start_deferred_reconversions()     # asked while a line was closing, kept for this lookup's end

    def finish_source_lookup(self, pairs, level=None, skip_missing=False):
        self.lookup_end()
        if self.close_when_idle and (getattr(self, 'line', None) is not None
                                     or not self.closing_after_recompile or self.cancel.is_set()):
            if getattr(self, 'line', None) is None:
                self.close()
            return
        if self.cancel.is_set():return
        # While closing, or for new paths, a missing ROM waits for later.
        if any(source is None for _,source in pairs) and (self.closing_after_recompile or skip_missing):
            pairs=[(game,source) for game,source in pairs if source is not None]
        self.locate_missing({'pairs':list(pairs),'level':level,'asked':{}})
    def locate_missing(self, state):
        """ROMs still missing: ask for the folder holding each console's ROMs, search
        it for all of that console's missing games at once, and ask again (another
        folder, or skip them) at most once per console. Cancelling any prompt stops
        the reconversion, as the former ROM picker did; skipped games are logged."""
        pairs,asked=state['pairs'],state['asked']
        missing={}
        for game,source in pairs:
            if source is None:missing.setdefault(game.system,[]).append(game)
        for system,games in missing.items():
            times=asked.get(system,0)
            if times>=2:continue
            name=get_profile(system).name
            if times==1:
                titles='\n'.join(game.title for game in games[:6])+('\n…' if len(games)>6 else '')
                answer=messagebox.askyesnocancel(APP_NAME,
                    self.tr('rom_folder_missing',console=name,count=len(games),titles=titles),parent=self.app)
                if answer is None:return
                if not answer:
                    asked[system]=2
                    return self.locate_missing(state)
            options={'initialdir':self.saved_rom_folder(system)} if self.saved_rom_folder(system) else {}
            folder=filedialog.askdirectory(parent=self.app,mustexist=True,
                title=self.tr('locate_rom_folder',console=name,count=len(games)),**options)
            if not folder:return
            asked[system]=times+1
            return self.search_rom_folder(state,system,games,Path(folder))
        chosen=[(game,source) for game,source in pairs if source is not None]
        for game,source in pairs:
            if source is None:self.messages.put(('log',self.tr('rom_skipped',title=game.title)))
        if chosen:self.begin_reconvert(chosen,state['level'])
        elif self.close_when_idle:self.close()

    def saved_rom_folder(self, system):
        """The ROM folder saved in Options for a console, when it exists."""
        variable=getattr(self,'rom_paths',{}).get(system)
        text=variable.get().strip() if variable is not None else ''
        return text if text and Path(text).expanduser().is_dir() else ''

    def search_rom_folder(self, state, system, games, folder):
        """Search a folder, off Tk, for every missing ROM of one console (the
        exact identity, subfolders and ZIPs included; nothing is written)."""
        self.lookup_begin(fresh=False)
        self.collection_status(self.tr('rom_searching'), spin=True)
        def worker():
            from .rom_sources import RomSources
            try:found=RomSources().resolve(games,{'rom_paths':{system:str(folder)}},cancel=self.cancel)
            except Exception:found=[(game,None) for game in games]
            self.messages.put(('rom_folder_searched',state,system,folder,found))
        threading.Thread(target=worker,daemon=True).start()

    def finish_folder_search(self, state, system, folder, found):
        self.lookup_end()
        if self.close_when_idle and (getattr(self, 'line', None) is not None
                                     or not self.closing_after_recompile or self.cancel.is_set()):
            if getattr(self, 'line', None) is None:
                self.close()
            return
        if self.cancel.is_set():return
        sources={id(game):source for game,source in found if source is not None}
        state['pairs']=[(game,sources.get(id(game),source)) for game,source in state['pairs']]
        if sources:
            # Kept in Options for the next time, and for the other searches of that console.
            variable=getattr(self,'rom_paths',{}).get(system)
            if variable is not None:
                variable.set(str(folder))
                try:save_preferences(self.preferences())
                except (OSError,ValueError,tk.TclError):pass
        text=self.tr('rom_folder_found',console=get_profile(system).name,found=len(sources),
                     total=len(found),folder=str(folder))
        self.messages.put(('log',text))
        self.collection_status(text)
        self.locate_missing(state)

    def begin_reconvert(self, chosen, level=None):
        """Reconvert `chosen` (game, source) pairs: one task per game on the conversion line (live_queue.py). Idle, a
        new line starts; while one runs (a batch of the queue or other reconversions), the games join it."""
        options = self.preferences()
        set_compression(options.get('compress_games', True))   # the option, for the games published by this reconversion
        use_shared = options.pop('use_shared_base', False)
        # Games converted at once per console (the line's limit), as in the queue.
        per_console=options.get('console_jobs') or {}
        for key in (*INTERFACE_PREFERENCES,'output','jobs','overwrite'):
            options.pop(key,None)
        # Always rebuild, but only the player shell when nothing else changed.
        options['force'] = True
        options['rediscover'] = False
        # "Go further": a discovery at the chosen level, whatever the console's setting.
        if level:
            options['scan_level'] = level
            options['rediscover'] = True
        jobs = core_budget.resolve_conversions(self.jobs.get())
        line = getattr(self, 'line', None)
        if line is not None and not self.joinable():
            # The line is closing (its end is not drained yet) or was stopped: never a second line beside it. A
            # closing line's reconversions start once it has ended (start_deferred_reconversions); after Stop, none.
            if self.cancel.is_set() or getattr(self, 'updating', False):
                self.messages.put(('log', self.tr('queue_closed')))
            else:
                self.deferred_reconversions = [*(getattr(self, 'deferred_reconversions', None) or []), (chosen, level)]
            return
        if line is not None:
            # The line's limit governs a reconversion that joins it: its numbers, not the preferences read now.
            side = line.reconvert_side or ReconvertSide(self, line)
            def taken():
                line.reconvert_side = side      # only once the line took the games: a refusal leaves no « 0 » summary
            if not line.add_tasks(side.tasks(chosen, options, line.jobs, line.per_console, use_shared), taken):
                self.deferred_reconversions = [*(getattr(self, 'deferred_reconversions', None) or []), (chosen, level)]
                return
            if self.compiled_view is not None:
                self.compiled_view.progress.start(15)
                self.compiled_view.status.set(self.tr('reconverting_games'))
            self.messages.put(('log', self.tr('queue_joined', count=len(chosen))))
            self.update_queue_pill()
            return
        self.busy = self.converting = True
        self.cancel.clear()
        if getattr(self, 'stop_now', None) is not None:
            self.stop_now.clear()       # a queue unit joining this line reads it (a « Stop now » of an earlier run)
        line = self.open_line(jobs, per_console)
        side = line.reconvert_side = ReconvertSide(self, line)
        line.add_tasks(side.tasks(chosen, options, line.jobs, line.per_console, use_shared))
        self.set_controls(False)
        self.progress_pulse()    # the converter's own bar too: the player may switch to converter mode
        # Also started from the « Box art not found » window, before Compiled Games was ever opened.
        if self.compiled_view is not None:
            self.compiled_view.progress.start(15)
            self.compiled_view.clear_log()
            self.compiled_view.status.set(self.tr('reconverting_games'))
        self.update_queue_pill()
        threading.Thread(target=self.run_line, args=(line,), daemon=True).start()


class ReconvertSide:
    """The reconversions of a running line: one task per game (the conversion of 1.10.0's begin_reconvert, unchanged),
    their counts, results and shared paths. The shared base is asked once per reconversion asked, by its first task."""

    def __init__(self, window, line):
        self.window, self.line = window, line
        self.counts = {'success': 0, 'failed': 0}
        self.errors, self.results, self.shared = [], [], {}
        self.lock = threading.Lock()

    def tasks(self, chosen, options, jobs, per_console, use_shared):
        """(console, keys, work) for the line: one cartridge never converts twice at once (its identity is the key)."""
        window = self.window
        prepared, once = {}, threading.Lock()

        def shared_paths():
            # Like a batch from the queue: the shared base's paths first.
            with once:
                if 'paths' not in prepared:
                    keys = window.shared_rom_keys([(game.system, game.identity, source) for game, source in chosen],
                                                  options)
                    prepared['paths'] = window.prepare_shared_paths(keys, use_shared)
                    window.share_source(self.line, use_shared, keys, {game.system for game, _ in chosen})
                    with self.lock:
                        self.shared.update(prepared['paths'])
                return prepared['paths']

        def convert(pair):
            from .queue_state import console_jobs
            from .batch import _convert_in_budget, _embedded_export_identity, reported_owner
            from .freshness import digest
            from .compiled_games import game_from_report, refresh, read_json
            game,source = pair
            if window.cancel.is_set():return None
            shared = shared_paths()
            item = identify(source,game.system,identity=game.identity)
            if item.error or item.sha256 != game.identity:
                raise ValueError(window.tr('source_mismatch',title=game.title))
            game.source=str(source.resolve())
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
            folder = target.parent/'datas/reports'/item.key
            folder.mkdir(parents=True,exist_ok=True)
            games_at_once=console_jobs(jobs,per_console,game.system)
            result = _convert_in_budget(games_at_once,0,item,len(chosen),get_profile(item.system),target.parent,
                folder,target,[],lambda text:window.messages.put(('log',text)),
                {**options,'gb_parallel_games':games_at_once,'ng_parallel_games':games_at_once,'shared_paths':shared})
            with self.lock:
                self.results.append({**result,'system':item.system,'sha256':item.sha256})
            window.messages.put(('reconverted',game.system,game.identity,result['status'],result.get('message','')))
            if result['status'] in ('success','current'):
                retire_rebuilt(game, Path(result['report']))
                game = game_from_report(Path(result['report']),target.parent,source=str(source))
                window.compiled_inventory.remember(refresh(game,{}))
                window.note_conversion(result, game)
            return result

        def work(pair):
            try:
                result = convert(pair)
                if result is None:return
                with self.lock:
                    self.counts['success' if result['status'] in ('success','current') else 'failed'] += 1
                    if result['status']=='error':self.errors.append(result.get('message',''))
            except Exception as exc:
                with self.lock:
                    self.counts['failed'] += 1
                    self.errors.append(str(exc))
                window.messages.put(('log',str(exc)))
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
            window.messages.put(('log',str(exc)))
        window.forget_rejected_shared(self.shared, self.results)
        counts = dict(self.counts)
        if self.errors:counts['detail']=' · '.join(self.errors[:2])
        return counts
