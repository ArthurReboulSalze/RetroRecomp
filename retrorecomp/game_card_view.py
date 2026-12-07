"""Offline-first selected-game card. All file/network work stays off Tk."""
from io import BytesIO
import queue
import threading
import time
import tkinter as tk
from tkinter import font as tkfont, messagebox, ttk

from PIL import Image, ImageTk

from .themes import PALETTE as COLORS
from .game_details import Cards
from .systems import get_profile
from . import tk_later


class GameCardView(ttk.Frame):
    def __init__(self, parent, owner):
        super().__init__(parent,padding=(14,4,4,4))
        self.owner, self.tr = owner, owner.tr
        self.cards, self.game, self.token = Cards(), None, 0
        self.events, self.pending = queue.Queue(), False
        self.info_queue, self.info_current, self.info_count = [], None, 0
        self.info_active = False
        self.columnconfigure(0,weight=1)
        self.rowconfigure(1,weight=1,minsize=self.COVER_LEAST)
        self.title = ttk.Label(self,font=(owner.ui_font,12,'bold'),wraplength=285)
        self.title.grid(row=0,column=0,sticky='ew',pady=(0,8))
        # The image must not impose its original size on the resizable pane.
        self.cover_area=tk.Frame(self,bg=COLORS['field'],height=1,width=1)
        self.cover_area.grid(row=1,column=0,sticky='nsew')
        self.art = tk.Label(self.cover_area,bg=COLORS['field'],fg=COLORS['disabled'],borderwidth=0)
        self.art.place(relwidth=1,relheight=1)
        # A few light lines under the cover, no cell or scrollbar: the wheel
        # scrolls them, and they scroll themselves while left untouched.
        self.info=tk.Text(self,wrap='word',height=4,width=26,bg=COLORS['background'],
            fg=COLORS['muted'],relief='flat',borderwidth=0,padx=0,pady=0,cursor='arrow',
            font=(owner.ui_font,8),state='disabled',highlightthickness=0)
        self.info.grid(row=2,column=0,sticky='ew',pady=(6,0))
        self.info_hover, self.info_touched = False, time.monotonic()
        self.info.bind('<Enter>',lambda event:self.touch_info(True))
        self.info.bind('<Leave>',lambda event:self.touch_info(False))
        for sequence in ('<MouseWheel>','<Button-4>','<Button-5>'):
            self.info.bind(sequence,lambda event:self.touch_info(),add='+')
        tk_later.later(self,2500,self.scroll_info)
        footer=ttk.Frame(self)
        footer.grid(row=3,column=0,sticky='ew',pady=(6,0))
        self.message=tk.StringVar()
        self.notice=ttk.Label(footer,textvariable=self.message,style='Muted.TLabel',wraplength=290)
        tk_later.follow(self,self.message,self.update_notice)
        actions=ttk.Frame(footer)
        actions.pack(fill='x')
        actions.columnconfigure((0,1),weight=1,uniform='cover-actions')
        style=ttk.Style(self)
        style.configure('Card.TButton',font=(owner.ui_font,8),padding=(5,2))
        style.configure('Card.Primary.TButton',font=(owner.ui_font,8,'bold'),padding=(5,2))
        self.choose=ttk.Button(actions,command=self.choose_cover,style='Card.TButton',width=0)
        self.choose.grid(row=0,column=0,sticky='ew',padx=(0,3))
        self.find=ttk.Button(actions,command=self.search_cover,style='Card.TButton',width=0)
        self.find.grid(row=0,column=1,sticky='ew',padx=(3,0))
        self.fetch=ttk.Button(actions,command=self.search_info,style='Card.Primary.TButton',width=0)
        self.fetch.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(4,0))
        self.bind('<Configure>',self.resize)
        self.cover_area.bind('<Configure>',lambda event:self.draw_cover())
        self.payload=None
        self._cover_payload=None
        self._cover_image=None
        self._cover_render=None
        tk_later.later(self,80,self.drain)
        self.localize()
        self.select(None)

    def touch_info(self, hover=None):
        if hover is not None:self.info_hover = hover
        self.info_touched = time.monotonic()

    def scroll_info(self):
        """One line every 2.5 s after 5 s untouched; back to the top at the end."""
        if not self.winfo_exists():return
        if not self.info_hover and time.monotonic() - self.info_touched >= 5:
            first, last = self.info.yview()
            if last < 1:self.info.yview_scroll(1,'units')
            elif first > 0:
                self.info.yview_moveto(0)
                self.info_touched = time.monotonic()
        tk_later.later(self,2500,self.scroll_info)

    def localize(self):
        self.choose.configure(text=self.tr('card_choose_cover'))
        self.find.configure(text=self.tr('card_find_cover'))
        self.fetch.configure(text=self.tr('card_fetch_info'))

    def controls(self):
        state='normal' if self.game and not self.pending else 'disabled'
        for button in (self.choose,self.find,self.fetch):button.configure(state=state)
        if self.info_active:
            self.fetch.configure(text=self.tr('stop'),command=self.stop_info,state='normal')
        else:self.fetch.configure(text=self.tr('card_fetch_info'),command=self.search_info)

    def update_notice(self, *unused):
        if self.message.get():
            self.notice.pack(fill='x',before=self.fetch.master,pady=(0,4))
        else:self.notice.pack_forget()

    def select(self, game):
        self.game=game
        self.token+=1
        self.localize()
        self.title.configure(text=game.title if game else self.tr('card_select'))
        self.message.set(self.tr('card_loading') if game else '')
        self.payload=None
        self.draw_cover()
        self.show_metadata({})
        self.controls()
        if game:
            language=self.owner.language
            self.run('loaded',game,lambda:(self.cards.cover(game),self.cards.metadata(game,language)),busy=False)

    def run(self, kind, game, callback, *, busy=True):
        if busy:
            self.pending=True
            self.message.set(self.tr('card_searching'))
            self.controls()
        token=self.token
        def worker():
            try:self.events.put((kind,token,game,callback(),busy))
            except Exception:self.events.put(('error',token,game,None,busy))
        threading.Thread(target=worker,daemon=True).start()

    def resize(self, event):
        self.title.configure(wraplength=max(150,event.width-25))
        self.notice.configure(wraplength=max(120,event.width-25))
        tk_later.later(self,'idle',self.fit_height)

    INFO_LINES, COVER_LEAST = 4, 70

    def fit_height(self):
        """A short window (Arthur, 7 December 2026): the card keeps its buttons. Its few lines under the cover give way first (four,
        down to one: they scroll), then the cover's least height; from the card's request as if it had them all, so the same
        height always gives the same card."""
        height=self.winfo_height()
        if height<=1:return
        line=tkfont.Font(root=self,font=self.info.cget('font')).metrics('linespace')
        lines=int(self.info.cget('height'))
        cover=int(self.grid_rowconfigure(1)['minsize'])
        full=self.winfo_reqheight()+(self.INFO_LINES-lines)*line+(self.COVER_LEAST-cover)
        excess=max(0,full-height)
        lines=self.INFO_LINES-min(self.INFO_LINES-1,-(-excess//line))
        cover=max(0,self.COVER_LEAST-max(0,excess-(self.INFO_LINES-lines)*line))
        if lines!=int(self.info.cget('height')):self.info.configure(height=lines)
        if cover!=int(self.grid_rowconfigure(1)['minsize']):self.rowconfigure(1,minsize=cover)

    def draw_cover(self):
        if self.payload is not self._cover_payload:
            self._cover_payload=self.payload
            self._cover_image=None
            self._cover_render=None
            try:
                if self.payload:
                    with Image.open(BytesIO(self.payload)) as source:self._cover_image=source.convert('RGBA')
            except (OSError,ValueError):pass
        bounds=(max(1,self.cover_area.winfo_width()-4),max(1,self.cover_area.winfo_height()-4))
        render=(id(self._cover_image),bounds,self.tr('card_no_cover'))
        if render==self._cover_render:return
        self._cover_render=render
        self.photo=None
        if self._cover_image:
            image=self._cover_image.copy()
            image.thumbnail(bounds,Image.Resampling.LANCZOS)
            self.photo=ImageTk.PhotoImage(image,master=self)
        self.art.configure(image=self.photo or '',text='' if self.photo else self.tr('card_no_cover'))

    def show_metadata(self, data):
        lines=[]
        if self.game:lines.append(get_profile(self.game.system).name+'\n')
        for key in ('release','developer','publisher','genre','players'):
            if data.get(key):
                label='card_first_release' if key=='release' and data.get('release_scope')=='general' else 'card_'+key
                lines.append(self.tr(label)+': '+data[key])
        if data.get('description'):lines+=['',data['description']]
        elif data:lines+=['',self.tr('card_no_summary')]
        if data.get('provider'):
            lines+=['',data['provider']+' · '+data.get('language',''),data.get('license','')]
        if not data:lines.append(self.tr('card_info_empty'))
        self.info.configure(state='normal')
        self.info.delete('1.0','end')
        self.info.insert('1.0','\n'.join(lines))
        self.info.configure(state='disabled')
        self.info.yview_moveto(0)
        self.info_touched = time.monotonic()
        self.controls()

    def choose_cover(self):
        # The box-art window (gui_covers): drop or choose an image; it is applied to the exported game.
        if not self.game or self.pending:return
        self.owner.choose_card_cover(self.game,getattr(self,'payload',None))

    def search_cover(self, typed=''):
        if self.game and not self.pending:
            game=self.game
            def find():
                try:return self.cards.online_cover(game,typed)
                except Exception:return None        # a miss: the player may type the game's title (drain)
            self.run('cover',game,find)

    def ask_title(self, game):
        """The automatic search missed: ask for the game's title and search again by it (gui_cover_search)."""
        from .gui_cover_search import ask_cover_title
        if not self.game or self.pending or (game.system,game.identity)!=(self.game.system,self.game.identity):return
        typed=ask_cover_title(self.owner.app,self.tr,game.title,missed=True)
        if typed:self.search_cover(typed)

    def search_info(self):
        if not self.game or self.pending:return
        self.search_games([self.game],refresh=True)

    def search_games(self, games, *, refresh=False):
        if self.pending or not games:return
        self.info_queue=list(games)
        self.info_language=self.owner.language
        self.info_refresh=refresh
        self.info_count=0
        self.info_active=True
        self.next_info()

    def stop_info(self):
        # Let the single in-flight HTTPS request finish, then stop the queue.
        self.info_queue=[]
        self.fetch.configure(state='disabled')

    def next_info(self):
        from .game_metadata import search
        while self.info_queue:
            game=self.info_queue.pop(0)
            language=self.info_language
            if not self.info_refresh and self.cards.metadata(game,language):continue
            self.info_current=game
            self.run('candidates',game,lambda game=game:(language,search(game.title,game.system,language)))
            return
        self.info_active=False
        self.info_current=None
        self.pending=False
        self.owner.compiled_view.status.set(self.tr('card_batch_done',count=self.info_count))
        self.controls()

    def choose_candidate(self, rows):
        if len(rows)==1:return rows[0]
        panel=tk.Toplevel(self.owner.app)
        panel.title(self.tr('card_choose_match'))
        panel.transient(self.owner.app)
        panel.configure(bg=COLORS['background'])
        from .dialogs import center_dialog
        center_dialog(panel,self.owner.app,650,330)
        ttk.Label(panel,text=self.tr('card_choose_match'),padding=12).pack(anchor='w')
        table=ttk.Treeview(panel,columns=('title','date','provider'),show='headings',selectmode='browse',height=5)
        for key,label,width in (('title','game',330),('date','card_release',100),('provider','card_source',150)):
            table.heading(key,text=self.tr(label))
            table.column(key,width=width,minwidth=70)
        for i,row in enumerate(rows):table.insert('','end',iid=str(i),values=(row['title'],row.get('release',''),row['provider']))
        table.pack(fill='both',expand=True,padx=12)
        chosen=[]
        def accept():
            if table.selection():chosen.append(rows[int(table.selection()[0])]);panel.destroy()
        bottom=ttk.Frame(panel,padding=12)
        bottom.pack(fill='x')
        ttk.Button(bottom,text=self.tr('close'),command=panel.destroy).pack(side='right')
        ttk.Button(bottom,text=self.tr('card_use_match'),command=accept).pack(side='right',padx=8)
        table.bind('<Double-1>',lambda e:accept())
        panel.bind('<Escape>',lambda e:panel.destroy())
        panel.grab_set()
        self.wait_window(panel)
        return chosen[0] if chosen else None

    def drain(self):
        try:
            while True:
                kind,token,game,value,busy=self.events.get_nowait()
                if busy:self.pending=False
                current=self.game and (game.system,game.identity)==(self.game.system,self.game.identity)
                if kind=='loaded':
                    if token==self.token:
                        self.payload,metadata=value
                        self.draw_cover();self.show_metadata(metadata);self.message.set('')
                elif kind=='candidates':
                    language,rows=value
                    if not rows:
                        if current:self.message.set(self.tr('card_not_found'))
                        self.next_info()
                    else:
                        row=self.choose_candidate(rows)
                        if row:
                            from .game_metadata import complete
                            self.run('metadata',game,lambda game=game,language=language,row=row:self.cards.save_metadata(game,language,complete(row)))
                        else:
                            self.message.set('')
                            self.next_info()
                elif kind=='metadata':
                    self.info_count+=1
                    if current:
                        self.show_metadata(value)
                        self.message.set(self.tr('card_saved'))
                    self.next_info()
                elif kind=='cover' and current:
                    if value is None:
                        self.message.set(self.tr('card_cover_missed'))
                        tk_later.later(self,50,lambda game=game:self.ask_title(game))
                    else:
                        self.payload=value;self.draw_cover()
                        self.message.set(self.tr('card_cover_saved'))
                elif kind=='error':
                    if current:self.message.set(self.tr('card_failed'))
                    if busy and self.info_active and self.info_current is game:self.next_info()
                self.controls()
        except queue.Empty:pass
        tk_later.later(self,100,self.drain)
