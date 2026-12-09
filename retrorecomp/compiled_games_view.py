"""The converter's persistent collection view, shared by Windows and Linux."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .console_menu import console_names, profile_for_label
from .dialogs import center_dialog, popup_menu
from . import themes
from .themes import PALETTE as COLORS
from .gui_common import EDGE
from .gui_spinner import Spinner
from .ui_fonts import scaled
from .compiled_games import LEVEL_STARS, Game, default_roots, scan, refresh
from .path_profiles import STABLE_SHARED
from .paths import APP_NAME
from .platforms import open_local, target_id
from .updater import version_sort_key
from .systems import available_profiles, get_profile
from .netplay.lobby_check import session_capable
from . import run_priority, tk_later
PROFILES = available_profiles()
import subprocess

ATTENTION = {'new_hints', 'fallback', 'changed', 'unreadable'}
# Statuses a « Report missing » row shows as that instead (game_status): calm ones; a greyed, changed or new-hints row keeps
# its own word.
CALM = {'no_hints', 'covered'}
# How many file names the status line gives for games found without their report (then « … »).
NAMED = 3
# The folder to copy with the executable, as the player's system writes it.
REPORTS = str(Path('datas', 'reports'))


def attention(game) -> bool:
    """The row is one to review: its status, or no report beside it (Game.reportless)."""
    return game.status in ATTENTION or game.reportless and game.status in CALM


def game_status(game) -> str:
    """The catalogue key of the Conversion column: « Report missing », « Report rebuilt » (what it shows is what the exe
    said; nothing was measured), else the row's status."""
    if game.status in CALM and (game.reportless or game.rebuilt):
        return 'game_reportless' if game.reportless else 'game_rebuilt'
    return 'game_' + game.status


def reportless_note(tr, listed, unidentified, rebuilt=()) -> str:
    """The status line's sentence about games found without their report: those whose report the last scan `rebuilt`,
    `listed` rows « Report missing » (their folder could not be written), and the files that could not be listed at all
    (no ROM identity or no console folder), named."""
    parts = []
    if rebuilt:
        parts.append(tr('reportless_rebuilt', count=len(rebuilt)))
    if listed:
        parts.append(tr('reportless_listed', count=listed, folder=REPORTS))
    if unidentified:
        names = ', '.join(Path(path).name for path in unidentified[:NAMED]) + (', …' if len(unidentified) > NAMED else '')
        parts.append(tr('reportless_unlisted', count=len(unidentified), names=names, folder=REPORTS))
    return '  ·  '.join(parts)


# The consoles whose games the online service takes (conversion rewards): the stable tier of the shared
# knowledge, read from the profiles (path_profiles.STABLE_SHARED).
SHARED_CONSOLES = STABLE_SHARED


def base_key(game) -> str:
    """How the shared base names this game: 'system:identity', except Neo Geo,
    named by cartridge and BIOS together, which only its report holds."""
    if game.system == 'ng' and game.report:
        from .knowledge_exchange import report_game_key
        identity = report_game_key(game.report)[0]
        if identity:
            return f'ng:{identity}'
    return f'{game.system}:{game.identity}'


# The states filter: its last entry lists the games nobody finished at the Thorough level yet.
STATES = ('all_games', 'needs_attention', 'with_hints', 'missing_games', 'games_to_explore')
EXPLORE = STATES.index('games_to_explore')
# The depth coins "Go further" shows until "Games to explore" has read the
# server's figures (online.explored()['depth']), which then replace them.
EXTENDED_COINS = 20
THOROUGH_COINS = 40


def depth_coins(game, level, depth):
    """What finishing `game` at `level` brings: the server adds up the levels
    it passes, so Thorough from a Standard game also pays Extended."""
    extended = depth.get('extended', EXTENDED_COINS)
    if level == 'extended':
        return extended
    thorough = depth.get('thorough', THOROUGH_COINS)
    return thorough if LEVEL_STARS.get(game.level, 1) >= LEVEL_STARS['extended'] else extended + thorough


def stars(level):
    """Three small stars, lit for Standard, Extended and Thorough ('' while unknown)."""
    lit = LEVEL_STARS.get(level, 0)
    return '★' * lit + '☆' * (3 - lit) if lit else ''


class CompiledGamesView(ttk.Frame):
    def __init__(self, owner, parent):
        super().__init__(parent, padding=(EDGE, 0, EDGE, 0))   # the window's side margin (gui_common.EDGE)
        self.owner, self.tr, self.inventory = owner, owner.tr, owner.compiled_inventory
        self.events, self.running = queue.Queue(), False
        self.unidentified = []        # the last scan's executables that look like ours but could not be listed
        self.rebuilt = []             # the last scan's executables whose missing report it rebuilt
        self.relocation_attempted = False
        self.render_token = 0
        self.sort_key, self.reverse = 'title', False
        self.rows = {}
        self.game_process = None
        self.controller = None
        from .player_gamepad import Navigation
        self.navigation = Navigation()
        # The collection's actions share the main toolbar, right after the
        # queue/collection switch, instead of a second row of buttons.
        bar = owner.collection_actions
        # A picture only (a big hollow play triangle, gui_icons.HERO_PLAY, dark on gold), named by its hint; the text
        # stays on the button.
        from .gui_icons import HERO_PLAY
        self.play_button = owner.icon_button(bar,'play','tip_play',self.play,HERO_PLAY,managed=False,hero=True)
        self.play_button.pack(side='left')
        # Pictures only, named by their hints; the view enables them itself.
        self.scan_button = owner.icon_button(bar,'scan_games','tip_scan_games',self.scan,'refresh',managed=False)
        self.scan_button.pack(side='left',padx=(8,0))
        self.add_button = owner.icon_button(bar,'scan_folder','tip_scan_folder',self.add_folder,'add_exe_folder',managed=False)
        self.add_button.pack(side='left',padx=(6,0))
        self.stop_button = owner.icon_button(bar,'stop','tip_stop',owner.stop,'stop',managed=False)
        self.summary = tk.StringVar()
        filters = ttk.Frame(self)
        filters.pack(fill='x',pady=(0,8))
        ttk.Label(filters,textvariable=self.summary,style='Muted.TLabel').pack(side='right',padx=(12,0))
        self.console, self.state, self.search = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.consoles = ttk.Combobox(filters,textvariable=self.console,state='readonly',width=22)
        self.consoles.pack(side='left')
        self.states = ttk.Combobox(filters,textvariable=self.state,state='readonly',width=27)
        self.states.pack(side='left',padx=8)
        self.favorites = tk.BooleanVar(value=False)
        self.favorite_filter = ttk.Checkbutton(filters,text=self.tr('favorites_only'),variable=self.favorites,command=self.render)
        self.favorite_filter.pack(side='left',padx=(0,8))
        ttk.Label(filters,text=self.tr('search')).pack(side='left',padx=(8,6))
        search = ttk.Entry(filters,textvariable=self.search)
        search.pack(side='left',fill='x',expand=True)
        self.search_after = None
        tk_later.follow(self,self.search,self.search_changed)
        self.consoles.bind('<<ComboboxSelected>>',lambda e:self.render())
        self.states.bind('<<ComboboxSelected>>',lambda e:self.states_changed())
        panes = self.panes = ttk.Panedwindow(self,orient='horizontal')
        panes.pack(fill='both',expand=True)
        frame = ttk.Frame(panes)
        panes.add(frame,weight=3)
        from .game_card_view import GameCardView
        self.card = GameCardView(panes,owner)
        panes.add(self.card,weight=1)
        tk_later.later(self,'idle',lambda:panes.sashpos(0,max(460,self.winfo_width()-340)))
        self.columns = ('favorite','title','system','level','version','hints','status')
        # The games someone already finished at the Thorough level (online.explored), once
        # asked, and when (time.monotonic()); asked again after online.SHOP_REFRESH.
        self.explored, self.explored_at, self.explored_asking = None, 0.0, False
        self.table = ttk.Treeview(frame,columns=self.columns,show='headings',selectmode='extended')
        for key,width in zip(self.columns,(36,200,115,62,95,75,200)):
            self.table.column(key,width=width,minwidth=32 if key=='favorite' else 65,stretch=key in ('title','status'),anchor='center' if key=='favorite' else 'w')
            self.table.heading(key,command=lambda k=key:self.sort(k))
        bar = ttk.Scrollbar(frame,command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        self.table.pack(fill='both',expand=True)
        tints = themes.status_tints()      # the default look's literals; blends of the status colour into the field elsewhere
        for tag,background,color in (('new_hints',tints['new_hints'],COLORS['gold_hover']),
                ('fallback',tints['bad'],COLORS['error']),('missing',COLORS['field'],COLORS['disabled']),
                ('changed',tints['bad'],COLORS['error']),('unreadable',tints['bad'],COLORS['error']),
                ('covered',tints['covered'],COLORS['success']),('reportless',tints['new_hints'],COLORS['gold_hover'])):
            self.table.tag_configure(tag,background=background,foreground=color)
        self.table.tag_configure('odd',background=COLORS['odd_row'])
        self.table.bind('<Button-3>',self.context_menu)
        self.table.bind('<Button-1>',self.star_clicked)
        self.table.bind('<Double-1>',lambda e:self.play())
        self.table.bind('<Delete>',self.delete_games)          # the same dialog as the menu's « Delete game… »
        self.table.bind('<<TreeviewSelect>>',self.selection)
        # The Version cell of a game compatible with a newer converter: « Converted with 1.9.0 · compatible 1.9.1 ».
        from .tooltips import Tooltip
        self.version_cell = None
        self.version_tip = Tooltip(self.table,self.version_hint,place=self.version_box)
        self.table.bind('<Motion>',self.version_motion,add='+')
        self.table.bind('<Return>',lambda e:self.play())
        # The foot (the status line, the converter's last lines, the hint) is packed from the bottom before the list and its card:
        # on a short window they give way, never the foot (Arthur, 7 December 2026: cut at the window's least height).
        bottom = self.foot = ttk.Frame(self)
        bottom.pack(side='bottom',fill='x',pady=(10,0),before=panes)
        self.status = tk.StringVar()
        # The window's small spinning circle (gui_spinner), as conversion mode's indicator has it: it replaces the yellow bar.
        self.progress = Spinner(bottom,size=scaled(self,14))
        self.progress.pack(side='left',padx=(0,8))
        ttk.Label(bottom,textvariable=self.status,style='Muted.TLabel',wraplength=820).pack(side='left')
        # The last one or two converter lines, quiet and unframed.
        self.log_lines = deque(maxlen=2)
        self.log_text = tk.StringVar()
        self.log_label = ttk.Label(self,textvariable=self.log_text,style='Muted.TLabel',
                                   font=('Consolas',8),justify='left')
        self.detail = tk.StringVar(value=self.tr('compiled_hint'))
        self.detail_label = ttk.Label(self,textvariable=self.detail,style='Muted.TLabel',wraplength=1000)
        self.detail_label.pack(side='bottom',anchor='w',before=bottom)
        self.localize()
        self.render()
        tk_later.later(self,80,self.drain)
        self.played = None
        tk_later.later(self,1000,self.watch_played)
        tk_later.later(self,'idle',self.relocate)
        tk_later.later(self,'idle',self.start_controller)
        self.bind('<Destroy>',self.close_controller,add=True)

    def start_controller(self):
        try:
            from .player_gamepad import Controller, light_choice
            self.controller = Controller(light=light_choice(self.owner))
        except (OSError, AttributeError):
            # Mouse and keyboard remain available on hosts with no controller
            # backend. A packaged app supplies the small native SDL bridge.
            return
        tk_later.later(self,40,self.poll_controller)

    def close_controller(self,event=None):
        if event is not None and event.widget is not self:return
        if self.controller:
            self.controller.close()
            self.controller = None

    def poll_controller(self):
        if not self.winfo_exists() or not self.controller:return
        if not self.winfo_ismapped():
            # Hidden (the queue, Options or the front-end, which reads the pad itself): no pad is read for this list.
            tk_later.later(self,250,self.poll_controller)
            return
        active = self.game_process is not None and self.game_process.poll() is None
        if self.game_process is not None and not active:
            self.game_process = None
        focus = self.focus_displayof()
        enabled = (self.winfo_viewable() and not active and not self.running
            and not self.owner.busy and not self.owner.updating and focus is not None
            and focus.winfo_toplevel() is self.owner.app and self.grab_current() is None)
        try:
            action = self.navigation.update(self.controller.poll(),time.monotonic(),enabled)
        except OSError:
            self.close_controller(); return
        if action == 'play':self.play()
        elif action in (-1,1):
            rows = self.table.get_children()
            if rows:
                current = self.table.focus()
                index = rows.index(current) if current in rows else (-1 if action==1 else len(rows))
                row = rows[max(0,min(len(rows)-1,index+action))]
                self.table.selection_set(row)
                self.table.focus(row)
                self.table.see(row)
        tk_later.later(self,40,self.poll_controller)

    def quiet_refresh(self, games=None, every=0):
        """Re-read only rows whose files changed (see the application)."""
        if not self.running:
            self.owner.quiet_refresh_collection(games, every)

    def watch_played(self):
        """A game launched from Play wrote its discoveries on exit: show them."""
        if not self.winfo_exists():return
        process = self.game_process
        if self.played is not None and (process is None or process.poll() is not None):
            played, self.played = self.played, None
            self.quiet_refresh([played])
        tk_later.later(self,1000,self.watch_played)

    def relocate(self):
        if (self.inventory.relocation_pending and not self.relocation_attempted
                and not self.running and not self.owner.busy and not self.owner.updating):
            self.relocation_attempted = True
            self.work(self.inventory.relocate)

    def localize(self):
        self.play_button.configure(text=self.tr('play'))
        self.scan_button.configure(text=self.tr('scan_games'))
        self.add_button.configure(text=self.tr('scan_folder'))
        self.stop_button.configure(text=self.tr('stop'))
        self.card.localize()
        self.favorite_filter.configure(text=self.tr('favorites_only'))
        self.consoles.configure(values=[self.tr('all_consoles'), *console_names(PROFILES)])
        self.consoles.current(0)
        self.states.configure(values=[self.tr(k) for k in STATES])
        self.states.current(0)
        for key,label in zip(self.columns,('favorite_star','game','console','scan_stars','build_version','saved_hints','conversion')):
            self.table.heading(key,text=self.tr(label))

    def sort(self,key):
        self.reverse = not self.reverse if key == self.sort_key else False
        self.sort_key = key
        self.render()

    def search_changed(self,*args):
        tk_later.cancel(self,self.search_after)
        self.search_after = tk_later.later(self,160,self.render)

    def console_filter(self):
        """The machine the console filter shows (its id), found by the label chosen; None: all consoles."""
        profile = profile_for_label(PROFILES, self.consoles.get())
        return profile.id if profile else None

    def render(self):
        self.search_after = None
        self.conversion_state()
        self.render_token += 1
        token = self.render_token
        selected = {self.rows[r].key for r in self.table.selection() if r in self.rows}
        self.rows = {}
        self.table.delete(*self.table.get_children())
        all_games = self.inventory.snapshot()
        self.summary.set(self.tr('compiled_summary',count=len(all_games),
            attention=sum(attention(g) for g in all_games),
            hints=sum(g.hints for g in all_games)))
        self.owner.update_new_paths()
        system = self.console_filter()
        state = self.states.current()
        text = self.search.get().casefold().strip()
        explored = (self.explored or {}).get('games') or {}
        games = [g for g in all_games if (system is None or g.system==system)
            and (not self.favorites.get() or g.favorite)
            and (state!=1 or attention(g)) and (state!=2 or g.hints)
            and (state!=3 or g.status=='missing')
            and (state!=EXPLORE or self.to_explore(g, explored)) and (not text or text in
                (g.title+' '+get_profile(g.system).name+' '+g.identity).casefold())]
        key = lambda g:((not g.favorite,g.title.casefold()) if self.sort_key=='favorite' else get_profile(g.system).name if self.sort_key=='system' else
                       self.tr(game_status(g)) if self.sort_key=='status' else LEVEL_STARS.get(g.level,0) if self.sort_key=='level'
                       else version_sort_key(g.compatible or g.version) if self.sort_key=='version' else getattr(g,self.sort_key))
        games.sort(key=key,reverse=self.reverse)
        tag = lambda g:'reportless' if game_status(g)=='game_reportless' else g.status
        def insert(start=0):
            if token != self.render_token or not self.winfo_exists():return
            for index,g in enumerate(games[start:start+60],start):
                row = self.table.insert('','end',values=('★' if g.favorite else '☆',g.title,get_profile(g.system).name,
                    stars(g.level),g.compatible or g.version or '—',g.hints,self.tr(game_status(g))),
                    tags=('odd',tag(g)) if index%2 else (tag(g),))
                self.rows[row] = g
                if g.key in selected:self.table.selection_add(row)
            if start+60<len(games):tk_later.later(self,1,lambda:insert(start+60))
        insert()
        self.status.set(self.tr('games_count',count=len(games)) if games else self.tr('compiled_empty'))
        note = reportless_note(self.tr,sum(g.reportless for g in all_games),self.unidentified,self.rebuilt)
        if note:self.status.set(f'{self.status.get()}  ·  {note}')
        if state==EXPLORE:
            self.ask_explored()
            # What the first one to finish a game at the Thorough level earns (the server's figure).
            bonus = (self.explored or {}).get('explorer')
            self.status.set(self.tr('explore_status',count=len(games),coins=bonus if bonus is not None else '—')
                            if self.explored is not None else self.tr('explore_loading'))
        labels = ('favorite_star','game','console','scan_stars','build_version','saved_hints','conversion')
        for key,label in zip(self.columns,labels):
            self.table.heading(key,text=self.tr(label)+('  ▼' if self.reverse else '  ▲') if key==self.sort_key else self.tr(label))

    @staticmethod
    def to_explore(game, explored):
        """A game of a console the service takes that nobody has finished at the
        Thorough level yet (this player included)."""
        return (game.system in SHARED_CONSOLES and game.level != 'thorough'
                and base_key(game) not in explored)

    def states_changed(self):
        """The states filter; "Games to explore" asks the service (ask_explored)."""
        self.render()

    def ask_explored(self, now=None):
        """While "Games to explore" is shown: the explored games, asked again
        once the last answer is online.SHOP_REFRESH (half an hour, the cache of
        online.explored) old; one question at a time. The last answer stays
        shown meanwhile."""
        from . import online
        now = time.monotonic() if now is None else now
        if self.explored_asking or (self.explored is not None and now - self.explored_at < online.SHOP_REFRESH):
            return
        self.explored_asking = True
        def worker():
            try:
                found = online.explored() if online.sending_available() else {'games': {}, 'explorer': None}
            except Exception:
                found = {'games': {}, 'explorer': None}
            self.events.put(('explored', found))
        threading.Thread(target=worker,daemon=True).start()

    def star_clicked(self,event):
        if self.running:return 'break'
        row=self.table.identify_row(event.y)
        if row in self.rows and self.table.identify_column(event.x)=='#1':
            game=self.rows[row]
            self.inventory.set_favorite(game,not game.favorite)
            self.render()
            return 'break'

    def toggle_favorites(self):
        games=self.chosen()
        value=not all(g.favorite for g in games)
        self.inventory.set_favorites(games,value)
        self.render()

    def selection(self,event=None):
        games = self.chosen()
        if len(games)==1:
            g = games[0]
            self.detail.set(f'{g.executable}  ·  {g.target or "—"}'
                            +('\n'+self.tr('reportless_detail',folder=REPORTS) if g.reportless else
                              '\n'+self.tr('rebuilt_detail') if g.rebuilt else ''))
        else:self.detail.set(self.tr('compiled_hint'))
        self.card.select(games[0] if len(games)==1 else None)

    def chosen(self):
        return [self.rows[r] for r in self.table.selection() if r in self.rows]

    def hovered_version(self):
        """(row, game) when the pointer is over the Version cell of a game shown as compatible with a newer version."""
        x = self.table.winfo_pointerx()-self.table.winfo_rootx()
        y = self.table.winfo_pointery()-self.table.winfo_rooty()
        row = self.table.identify_row(y)
        if row in self.rows and self.table.identify_column(x)=='#%d'%(self.columns.index('version')+1):
            game = self.rows[row]
            if game.compatible:return row,game
        return None,None

    def version_hint(self):
        row,game = self.hovered_version()
        return self.tr('version_compatible',built=game.version or '—',compatible=game.compatible) if game else ''

    def version_box(self):
        row,game = self.hovered_version()
        return self.table.bbox(row,'version') or None if row else None

    def version_motion(self,event):
        cell = (self.table.identify_row(event.y),self.table.identify_column(event.x))
        if cell != self.version_cell:
            self.version_cell = cell
            self.version_tip.hide()
            if self.hovered_version()[1] is not None:self.version_tip.schedule()

    def context_menu(self,event):
        row = self.table.identify_row(event.y)
        if not row:return
        if row not in self.table.selection():self.table.selection_set(row)
        menu = tk.Menu(self,tearoff=False,bg=COLORS['button'],fg=COLORS['text'],
                       activebackground=COLORS['selected'],activeforeground=COLORS['gold_hover'])
        menu.add_command(label=self.tr('play'),command=self.play)
        # Multiplayer (STUDY 15): host a room with this game chosen; greyed, with the reason, on a console whose exports
        # cannot play a session yet (the profile's netplay_session), or with several games selected.
        picked = self.chosen()
        single = picked[0] if len(picked)==1 else None
        offered = single is not None and session_capable(single.system)
        label = self.tr('mp_host_game')
        if single is not None and not offered:label = f"{label} ({self.tr('mp_not_offered')})"
        menu.add_command(label=label,command=lambda game=single:self.owner.show_multiplayer(pick=game),
                         state='normal' if offered else 'disabled')
        menu.add_command(label=self.tr('favorite_remove' if all(g.favorite for g in self.chosen()) else 'favorite_add'),command=self.toggle_favorites)
        menu.add_command(label=self.tr('card_fetch_info'),command=lambda:self.card.search_games(self.chosen()),
                         state='disabled' if self.card.pending else 'normal')
        # The box-art window (gui_covers): one row per selected game, applied to the exports.
        menu.add_command(label=self.tr('cover_into_exe'),command=lambda:self.owner.choose_compiled_covers(self.chosen()))
        # The covers the front-end shows (found online or chosen), into these executables (cover_apply.py, never a reconversion).
        menu.add_command(label=self.tr('compiled_apply_front_end_covers'),command=lambda:self.owner.apply_front_end_covers(
            self.chosen(),self.ask_cover_apply))
        if single is not None and self.owner.cover_undo_possible(single):
            menu.add_command(label=self.tr('front_end_undo_cover'),command=lambda game=single:self.owner.undo_applied_cover(game))
        menu.add_separator()
        # Reconvert and Go further: idle, or joining a conversion that runs (the converter's line, live_queue.py).
        menu.add_command(label=self.tr('reconvert'),command=lambda:self.owner.reconvert_games(self.chosen()),
                         state='disabled' if self.running or not self.owner.can_reconvert() else 'normal')
        menu.add_command(label=self.tr('rescan'),command=self.rescan,
                         state='disabled' if self.running else 'normal')
        # Go further: a discovery at the Extended or Thorough level, with the coins it may bring.
        chosen = self.chosen()
        idle = not self.running and self.owner.can_reconvert()
        depth = ((self.explored or {}).get('depth') or {})
        for level in ('extended','thorough'):
            deeper = [g for g in chosen if LEVEL_STARS.get(g.level,1) < LEVEL_STARS[level]]
            if deeper:
                shared = all(g.system in SHARED_CONSOLES for g in deeper)
                # Per game; several games at different levels: what each one earns at least.
                coins = min(depth_coins(g,level,depth) for g in deeper)
                menu.add_command(label=self.tr('go_further_'+level+('_coins' if shared else ''),coins=coins),
                                 command=lambda games=deeper,level=level:self.owner.go_deeper(games,level),
                                 state='normal' if idle else 'disabled')
        menu.add_command(label=self.tr('open_folder'),command=lambda:open_local(Path(self.chosen()[0].executable).parent))
        # Custom settings (game_profiles.py, D36): a tick for one game; greyed, with the reason, for an export that predates
        # profiles. The reset is there once the game has a profile.
        hint = self.owner.custom_settings_hint(single) if single is not None else None
        label = self.tr('custom_settings')
        if hint:label = f"{label} ({self.tr(hint)})"
        ticked = tk.BooleanVar(master=menu,value=single is not None and self.owner.custom_settings_on(single))
        menu._ticked = ticked                         # the menu keeps the variable its tick shows
        menu.add_checkbutton(label=label,variable=ticked,command=lambda game=single:self.owner.toggle_custom_settings(game),
                             state='normal' if single is not None and not hint else 'disabled')
        if single is not None and self.owner.custom_settings_profile(single):
            menu.add_command(label=self.tr('custom_settings_reset'),command=lambda game=single:self.reset_custom_settings(game))
        menu.add_separator()
        # A game that was created but is wrong: the report carries its conversion report.
        menu.add_command(label=self.tr('report_problem'),command=lambda:self.owner.report_game_problem(self.chosen()[0]),
                         state='normal' if len(self.chosen())==1 and self.owner.report_available() else 'disabled')
        menu.add_separator()
        # The owner's request of 27 November 2026, here only (never in the front-end): the exe and its report, after a dialog.
        menu.add_command(label=self.tr('delete_game'),command=self.delete_games,
                         state='disabled' if self.running or self.owner.busy or self.owner.updating else 'normal')
        popup_menu(menu,event.x_root,event.y_root)

    def reset_custom_settings(self, game):
        """« Reset custom settings »: after a question that names the game; not while the converter's own start of it runs
        (the owner says so)."""
        if self.owner.game_running(game):
            self.owner.reset_custom_settings(game)
            return
        if messagebox.askyesno(APP_NAME,f"{game.title}\n\n{self.tr('custom_settings_reset_question')}",icon='warning',
                               default='no',parent=self.owner.app):
            self.owner.reset_custom_settings(game)

    def ask_cover_apply(self, text, go):
        """The question of « Apply the front-end covers to the games » (or, with nothing to change, its sentence alone)."""
        if go is None:
            messagebox.showinfo(APP_NAME, text, parent=self)
        elif messagebox.askyesno(APP_NAME, text, parent=self, default=messagebox.NO):
            go()

    def delete_games(self, event=None):
        """« Delete game… » (the menu, or Delete on the list): the selected games' executables and reports, after a dialog
        that names them (game_removal says what may go). Refused while a conversion, an update or a scan runs, and for a
        game that is running."""
        games = self.chosen()
        if not games:return 'break'
        parent = self.owner.app
        if self.running or self.owner.busy or self.owner.updating:
            messagebox.showinfo(APP_NAME,self.tr('delete_game_busy'),parent=parent);return 'break'
        playing = self.game_process is not None and self.game_process.poll() is None
        if playing and any(g.executable == getattr(self.played,'executable',None) for g in games):
            messagebox.showinfo(APP_NAME,self.tr('delete_game_running'),parent=parent);return 'break'
        from .game_removal import Refused, plan, share_out
        roots = [*default_roots(self.owner.preferences()),*map(Path,self.inventory.roots)]
        plans, refused = [], []
        leaving = {game.identity for game in games}       # games of one file deleted together take their shared saves once
        for game in games:
            try:plans.append(plan(game,roots,leaving))
            except Refused:refused.append(game.title)
        share_out(plans)
        if refused:
            messagebox.showwarning(APP_NAME,self.tr('delete_game_refused',titles=', '.join(refused)),parent=parent)
        if not plans:return 'break'
        with_saves = self.delete_dialog(plans)
        if with_saves is None:return 'break'
        from .game_removal import delete
        errors = []
        for item in plans:
            try:
                delete(item,with_saves)
                self.inventory.forget(item.game)       # out of the list at once (the same rule as a scan: it is gone)
            except (OSError, subprocess.SubprocessError) as error:
                errors.append(f'{item.game.title}: {error}')
        self.inventory.save()
        self.render()
        front_end = getattr(self.owner,'front_end_view',None)
        if front_end is not None:front_end.library_refreshed()
        self.status.set(self.tr('delete_game_done',count=len(plans)-len(errors)))
        if errors:
            messagebox.showerror(APP_NAME,self.tr('delete_game_failed',errors='\n'.join(errors)),parent=parent)
        return 'break'

    def delete_dialog(self, plans):
        """The confirmation: what goes (paths), whether it can come back from the Recycle Bin, the saves box (unticked),
        what stays. Returns None (Cancel, Escape, closed) or whether the saves go too."""
        owner, background = self.owner, COLORS['background']
        window = tk.Toplevel(owner.app)
        window.withdraw()
        window.title(APP_NAME+' - '+self.tr('delete_game_title'))
        window.configure(bg=background)
        window.transient(owner.app)
        body = tk.Frame(window,bg=background,padx=18,pady=14,highlightthickness=1,highlightbackground=COLORS['gold'])
        body.pack(fill='both',expand=True)
        font = (owner.ui_font,10)
        tk.Label(body,text=self.tr('delete_game_question',count=len(plans)),bg=background,fg=COLORS['text'],font=font,
                 wraplength=560,justify='left').pack(anchor='w')
        lines = []
        for item in plans:
            lines.append(item.game.title)
            lines.extend('    '+str(path) for path in item.files)
        listing = tk.Text(body,height=min(12,len(lines)),width=80,wrap='none',bg=COLORS['field'],fg=COLORS['text'],
                          font=(owner.ui_font,9),relief='flat',highlightthickness=1,highlightbackground=COLORS['subtle_border'])
        listing.insert('1.0','\n'.join(lines))
        listing.configure(state='disabled')
        listing.pack(fill='both',expand=True,pady=(10,0))
        trash = all(item.trash for item in plans)
        tk.Label(body,text=self.tr('delete_game_trash' if trash else 'delete_game_final'),bg=background,
                 fg=COLORS['muted'] if trash else COLORS['error'],font=(owner.ui_font,9),wraplength=560,justify='left').pack(anchor='w',pady=(8,0))
        saves = sum(len(item.saves) for item in plans)
        with_saves = tk.BooleanVar(master=window,value=False)
        box = ttk.Checkbutton(body,text=self.tr('delete_game_saves',count=saves),variable=with_saves)
        box.pack(anchor='w',pady=(10,0))
        if not saves:box.state(['disabled'])
        tk.Label(body,text=self.tr('delete_game_kept'),bg=background,fg=COLORS['muted'],font=(owner.ui_font,9),
                 wraplength=560,justify='left').pack(anchor='w',pady=(6,0))
        if any(getattr(item,'kept',None) for item in plans):
            # one game of a file of several: the saves it shares with another game of that file stay (game_removal.kept_saves)
            tk.Label(body,text=self.tr('delete_game_shared_kept'),bg=background,fg=COLORS['muted'],font=(owner.ui_font,9),
                     wraplength=560,justify='left').pack(anchor='w',pady=(6,0))
        answer = [None]
        def confirm():
            answer[0] = bool(with_saves.get())
            window.destroy()
        buttons = tk.Frame(body,bg=background)
        buttons.pack(fill='x',pady=(16,0))
        cancel = ttk.Button(buttons,text=self.tr('knowledge_cancel'),command=window.destroy)
        cancel.pack(side='right')
        ttk.Button(buttons,text=self.tr('delete_game_confirm'),command=confirm).pack(side='right',padx=(0,8))
        window.bind('<Escape>',lambda event:window.destroy())
        self.delete_window = window                    # for the tests
        window.update_idletasks()
        center_dialog(window,owner.app,window.winfo_reqwidth(),window.winfo_reqheight(),measured=True)
        window.deiconify()
        window.grab_set()
        cancel.focus_set()                             # Enter on the dialog cancels: deleting takes the button
        owner.app.wait_window(window)
        return answer[0]

    def is_running(self, game):
        """This game is the one this view started and it still runs."""
        return (self.game_process is not None and self.game_process.poll() is None
                and getattr(self.played,'executable',None) == game.executable)

    def play(self):
        games = self.chosen()
        if len(games)==1:self.owner.launch_compiled_game(games[0])

    def launch(self, game):
        """Start one compiled game (this view's Play and the front-end's); one at a time. True once started."""
        if self.running:return False
        if self.game_process is not None and self.game_process.poll() is None:return False
        if game.target != target_id():
            messagebox.showinfo(APP_NAME,self.tr('game_other_platform'),parent=self.owner.app)
            return False
        try:
            path = Path(game.executable)
            from .game_logs import new_game_log
            log = new_game_log(path)        # what the game says (datas/logs/games), kept small; None: nowhere, as before
            output = open(log,'wb') if log is not None else subprocess.DEVNULL
            try:
                self.game_process = subprocess.Popen([str(path)],cwd=path.parent,stdout=output,stderr=subprocess.STDOUT,
                                                     env=self.owner.game_environment(game),
                                                     creationflags=run_priority.player_flags())
            finally:
                if log is not None:output.close()
            self.played = game
            return True
        except OSError:
            messagebox.showerror(APP_NAME,self.tr('game_launch_failed'),parent=self.owner.app)
            return False

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.owner.app,title=self.tr('scan_folder'))
        if folder:
            path = str(Path(folder).resolve())
            if path not in self.inventory.roots:self.inventory.roots.append(path)
            self.scan()

    def scan(self):
        preferences = self.owner.preferences()
        roots = [*default_roots(preferences),*map(Path,self.inventory.roots)]
        found, rebuilt = [], []
        def worker():
            count = scan(self.inventory,roots,preferences,progress=lambda n:self.events.put(('progress',n)),unidentified=found,
                         rebuilt=rebuilt)
            self.unidentified, self.rebuilt = found, rebuilt     # read by render() once the scan's 'done' is drained
            return count
        self.work(worker)

    def rescan(self):
        games, preferences = self.chosen(), self.owner.preferences()
        def worker():
            from .compiled_games import gone
            for game in games:
                fresh = refresh(Game(**asdict(game)),preferences,verify_binary=True)
                # The same rule as Scan games and the quiet refresh: a deleted game leaves the list; one on a drive
                # that cannot be reached now stays, greyed.
                if fresh.status == 'missing' and gone(fresh.executable):self.inventory.forget(fresh)
                else:self.inventory.remember(fresh)
            self.inventory.save()
            return len(games)
        if games:self.work(worker)

    def work(self,callback):
        if self.running or self.owner.busy or self.owner.updating:return
        self.running = True
        self.scan_button.configure(state='disabled')
        self.add_button.configure(state='disabled')
        self.progress.start(15)
        self.status.set(self.tr('scanning_games'))
        def worker():
            try:self.events.put(('done',callback()))
            except Exception as exc:self.events.put(('error',str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def drain(self):
        self.conversion_state()
        self.relocate()
        try:
            while True:
                kind,value = self.events.get_nowait()
                if kind=='progress':self.status.set(self.tr('scanned_games',count=value))
                elif kind=='explored':
                    self.explored, self.explored_at, self.explored_asking = value, time.monotonic(), False
                    self.render()
                else:
                    self.running = False
                    self.progress.stop()
                    self.scan_button.configure(state='normal')
                    self.add_button.configure(state='normal')
                    self.render()
                    if kind=='error':self.status.set(self.tr('scan_failed'))
                    front_end = getattr(self.owner,'front_end_view',None)
                    if front_end is not None and getattr(self.owner,'front_end_visible',False):
                        front_end.library_refreshed()    # its ↻ (the same scan): the wall and its covers read again
        except queue.Empty:pass
        tk_later.later(self,100,self.drain)

    def show_log(self, text):
        """Keep the latest converter lines, one screen line each."""
        for line in str(text).splitlines() or ['']:
            line = line.strip()
            if line:self.log_lines.append(line if len(line) <= 150 else line[:149] + '\u2026')
        self.log_text.set('\n'.join(self.log_lines))
        if self.log_lines and not self.log_label.winfo_manager():
            self.log_label.pack(side='bottom',anchor='w',pady=(0,4),after=self.detail_label)   # above the hint, under the status

    def clear_log(self):
        self.log_lines.clear()
        self.log_text.set('')
        self.log_label.pack_forget()

    def conversion_state(self):
        """Called by drain() ten times a second: the buttons change only when the state does (configuring them anyway
        redrew them each time, 27 November 2026)."""
        busy = bool(self.owner.busy)
        state='disabled' if self.running or self.owner.busy or self.owner.updating else 'normal'
        if (busy, state) == getattr(self, '_conversion_shown', None):
            return
        self._conversion_shown = (busy, state)
        if busy:
            if not self.stop_button.winfo_manager():self.stop_button.pack(side='left',padx=(6,0))
        else:self.stop_button.pack_forget()
        self.scan_button.configure(state=state)
        self.add_button.configure(state=state)
