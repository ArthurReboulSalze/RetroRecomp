"""Check that the desktop form initializes with a ROM without showing a window."""
from pathlib import Path
import json
import os
import sys
import tkinter as tk
from tkinter import ttk
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# The check never reaches the online service: the account corner stays signed out.
os.environ['RETRO_RECOMP_SERVICE'] = ''
# Nor does it depend on this checkout's build tools: a fresh worktree without
# them must not stop on the "install tools / prepare dependencies" questions.
patch('retrorecomp.updater.missing_build_tools', return_value={}).start()
patch('retrorecomp.core.dependencies_ready', return_value=True).start()
# Nor does the start-up look for something new: no GitHub, no base manifest.
patch('retrorecomp.updater.check_for_update', return_value=None).start()
patch('retrorecomp.online.check_base', return_value=None, create=True).start()
# No message box ever reaches the screen (the check runs unattended, with no
# one to press OK): one the steps below do not answer themselves is answered
# here (OK, No, Cancel) and listed with the result.
from tkinter import messagebox as _messagebox
UNANSWERED = []


def _answer(name, value):
    def dialog(title=None, message=None, **options):
        UNANSWERED.append(f'{name}: {message}')
        return value
    return dialog


for _name, _value in (('showinfo', 'ok'), ('showwarning', 'ok'), ('showerror', 'ok'), ('askyesno', False),
                      ('askokcancel', False), ('askyesnocancel', None), ('askquestion', 'no'),
                      ('askretrycancel', False)):
    patch.object(_messagebox, _name, _answer(_name, _value)).start()
from retrorecomp.gui import launch, PROFILES
from retrorecomp.library import library_root, list_games
from retrorecomp.gameboy import list_memory
from retrorecomp.nes import list_memory as list_nes_memory
from retrorecomp.neogeo_knowledge import list_memory as list_ng_memory
from retrorecomp.cover_settings import defaults as cover_defaults
from retrorecomp.languages import LANGUAGES, LANGUAGE_NAMES
from retrorecomp import time_estimates
from tools.gui_patching import patch_gui, keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def smoke(window):
    window.withdraw()
    window.update_idletasks()
    assert window.title() == "Retro-Recomp"
    application = window._retro_application
    # The log panel's welcome (gui_welcome.py): armed while the window is hidden, nothing written yet; its last picture
    # holds the ASCII logo and the invite in English, then the developer's message (a fake one: RETRO_RECOMP_SERVICE is
    # empty, nothing is requested) as plain text; the first real log line clears it for good.
    from retrorecomp.gui_welcome import WELCOME_LOGO, MESSAGE_PREFIX
    from retrorecomp.announcement import pick
    from retrorecomp.i18n import tr as translate
    assert application.welcome['state'] == 'waiting' and application.log.get('1.0', 'end-1c') == ''
    application.welcome_finish()
    shown = application.log.get('1.0', 'end-1c')
    assert shown.split('\n')[:6] == list(WELCOME_LOGO) and translate('ready', 'en') in shown, shown
    text = pick({'active': True, 'message': 'Hello <b>players</b>' + chr(27), 'updated_utc': ''})
    application.welcome_announcement(('message', text))
    shown = application.log.get('1.0', 'end-1c')
    assert shown.endswith(MESSAGE_PREFIX + ' Hello <b>players</b> '), shown
    assert not application.session_log and application.welcome['job'] is None    # hidden: nothing left waiting
    application.messages.put(('log', 'First real line'))
    deadline = time.monotonic() + 5
    while application.welcome['state'] != 'gone' and time.monotonic() < deadline:
        window.update()
        time.sleep(0.01)
    assert application.log.get('1.0', 'end-1c') == 'First real line\n', application.log.get('1.0', 'end-1c')
    # The check must not depend on a user's local ROM collection or queue.
    fixtures = tempfile.TemporaryDirectory()
    for number in range(5):
        path = Path(fixtures.name) / f'Synthetic {number} (Europe).sms'
        path.write_bytes(bytes([number + 1]) * 8192)
    application.add_paths(Path(fixtures.name).glob('*.sms'))
    assert len(application.items) == len(list(application.table.get_children())) >= 5
    assert 'system' in application.table['columns'] and 'video' in application.table['columns']
    assert application.body.grid_rowconfigure(1)['weight'] == 1        # the queue area: left panel, list over the folded log
    assert application.side_panel.master is application.queue_area and application.queue_split.master is application.queue_area
    assert not hasattr(application, 'banner')      # no picture of the banner: the header, the help and the credits draw the wordmark
    # The console menu: short unique labels, a field wide enough for them, a drop-down as wide as its longest entry.
    labels = application.system_field.cget('values')
    assert len(labels) == len(set(labels)) == len(PROFILES) + 1 and 'Amiga 500' in labels and 'Amiga 1200' in labels
    assert int(application.system_field.cget('width')) == int(application.language_field.cget('width')) >= 14
    application.size_popdown(application.system_field)
    assert application.system_field.cget('postcommand')
    assert len(application.style.lookup('Header.TCombobox', 'postoffset').split()) == 4
    # The header draws the wordmark itself (no badge): rectangles tagged 'wordmark', the first at the side margin; the tagline
    # is left-aligned with it.
    wordmark_items = application.header.find_withtag('wordmark')
    assert wordmark_items and not application.header.find_withtag('banner')
    # One side margin for the whole window (gui_common.EDGE, 12 px on Arthur's choice of 16 Nov 2026): the wordmark, every
    # row of the body and the status bar, whose green dot and gold squares sit flush in the two bottom corners.
    from retrorecomp.gui_common import EDGE
    assert min(application.header.coords(item)[0] for item in wordmark_items) == float(EDGE)
    assert application.header.coords(application.brand_tagline)[0] == float(EDGE)
    rows = {int(widget.grid_info()['row']): widget for widget in application.body.grid_slaves()}
    assert all(int(str(rows[row].grid_info()['padx'])) == EDGE for row in (0, 1, 8)), \
        [(row, rows[row].grid_info()['padx']) for row in sorted(rows)]
    footer = application.status_dot.master
    assert footer.pack_slaves()[0] is application.status_dot
    assert application.status_dot.coords('dot')[0] == 0                                  # flush left
    squares = next(child for child in footer.pack_slaves() if isinstance(child, tk.Canvas)
                   and child is not application.status_dot)
    assert max(squares.coords(item)[2] for item in squares.find_all()) == int(squares.cget('width'))   # flush right
    assert application.tagline.master is application.footer_label.master
    initial_tuning = application.frames.get(), application.passes.get()
    before = len(application.items)
    application.add_paths([item.path for item in application.items.values()])
    assert len(application.items) == before
    # A folder is read in a worker with a progress bar; the window keeps living.
    import_folder = Path(fixtures.name) / 'import'
    import_folder.mkdir()
    for number in range(12):
        (import_folder / f'Imported {number} (Europe).sms').write_bytes(bytes([number + 40]) * 8192)
    application.import_paths([import_folder])
    deadline = time.monotonic() + 20
    while getattr(application, 'importing', False) and time.monotonic() < deadline:
        window.update()
        time.sleep(0.01)
    assert not application.importing and len(application.items) == before + 12, len(application.items)
    assert str(application.start_button.cget('state')) == 'normal'
    # Conversion time estimates (gui_estimates.py, assets/conversion-times.json), always on the reference PC: the queue
    # line when no single game is selected, with the first use apart; the clock under the status and in the running
    # row; the Stop dialog's reminder; the tools window's note.
    reference = 'Ryzen 9 3900X'
    application.table.selection_set(())
    application.first_use_state = None
    application.selection_changed()
    assert reference in application.detail.get(), application.detail.get()
    assert application.tr('estimate_first_download') not in application.detail.get()
    application.first_use_state = {'tools_missing': True, 'shared_missing': True}
    application.selection_changed()
    assert application.tr('estimate_first_build', time=application.duration(180, up=True)) in application.detail.get()
    application.first_use_state = None
    assert reference in application.first_use_note()
    rows, saved_rows = list(application.table.get_children()), application.active_rows
    application.active_rows = rows
    application.batch_estimate = application.rows_estimate(rows, first_use=False)
    application.batch_started, application.job_started = time.monotonic() - 90, {0: time.monotonic() - 65}
    application.set_status('batch_running', completed=0, total=len(rows), active=1)
    status = application.status.get()
    assert application.tr('batch_running', completed=0, total=len(rows), active=1) not in status, status   # the count is the indicator's alone
    assert '1:30' in status, status
    assert '1:05' in application.row_running_text(0)
    assert reference in application.stop_estimate_text()
    application.batch_started, application.batch_estimate, application.job_started = None, None, {}
    application.active_rows = saved_rows
    application.set_status('ready')
    assert application.status.get() == application.tr('ready')
    # A game already compiled in the output folder is offered for removal
    # once the whole addition is in; No leaves it out, Yes keeps it.
    from retrorecomp.batch import identify, system_output
    output = Path(fixtures.name) / 'out'
    compiled = Path(fixtures.name) / 'Synthetic compiled (Europe).sms'
    compiled.write_bytes(bytes([9]) * 8192)
    item = identify(compiled, 'sms')
    folder = system_output(output, item.system)
    (folder / 'datas/reports' / item.key).mkdir(parents=True)
    (folder / 'Synthetic compiled.exe').write_bytes(b'MZ')
    (folder / 'datas/reports' / item.key / 'conversion-report.json').write_text(json.dumps(
        {'executable': 'Synthetic compiled.exe', 'rom': {'sha256': item.sha256}, 'final_checks': [],
         'status': 'converted'}), encoding='utf-8')
    application.output.set(str(output))
    with patch.object(application.app, 'winfo_viewable', return_value=True), \
            patch.object(application, 'confirm_compiled', return_value=False) as asked:
        application.add_paths([compiled])
    assert asked.call_args.args == (1, 'Synthetic compiled'), asked.call_args
    assert compiled.resolve() not in {i.path for i in application.items.values()}
    with patch.object(application.app, 'winfo_viewable', return_value=True), \
            patch.object(application, 'confirm_compiled', return_value=True):
        application.add_paths([compiled])
    kept = [row for row, i in application.items.items() if i.path == compiled.resolve()]
    assert len(kept) == 1 and application.row_status[kept[0]] == 'created', kept
    application.remove_selected()
    # The two disks of one X68000 game make one row, from a playlist written
    # outside the disks' folder.
    if any(profile.id == 'x68' for profile in PROFILES):
        disks = Path(fixtures.name) / 'x68000'
        disks.mkdir()
        for number in (1, 2):
            (disks / f'Synthetic (Disk {number} of 2).dim').write_bytes(
                bytes([0, 1]) + bytes(254) + bytes([number]) * 8192)
        with patch('retrorecomp.rom_sources.data_directory', return_value=Path(fixtures.name) / 'datas'):
            application.add_paths([disks])
        added = [item for item in application.items.values() if item.system == 'x68']
        assert len(added) == 1 and added[0].path.suffix == '.m3u' and added[0].title == 'Synthetic', added
        assert added[0].path.is_relative_to(Path(fixtures.name) / 'datas/x68000-sets')
        assert sorted(p.name for p in disks.iterdir()) == ['Synthetic (Disk 1 of 2).dim', 'Synthetic (Disk 2 of 2).dim']
        before = len(application.items)
    row = application.table.get_children()[0]
    application.table.selection_set(row)
    application.selection_changed()
    assert str(application.video_field.cget('state')) == 'readonly'
    application.video_name.set('PAL')
    application.change_video()
    assert application.items[row].standard_override == 'pal'
    assert 'PAL' in application.table.set(row, 'video')
    application.video_name.set(application.tr('auto'))
    application.change_video()
    assert application.items[row].standard_override is None
    # a converted row whose choice changes is converted again, even when Auto had picked that very standard (7 Dec 2026)
    application.results[row] = {'status': 'done', 'video_standard': 'ntsc'}
    application.row_status[row] = 'done'
    application.video_name.set('NTSC')
    application.change_video()
    assert application.row_status[row] == 'waiting' and row not in application.results, application.row_status[row]
    application.video_name.set(application.tr('auto'))
    application.change_video()
    # the Video choice's hint says why it is greyed
    assert application.video_hint_key() == 'tip_video_timing'
    application.table.selection_set(())
    assert application.video_hint_key() == 'tip_video_one_row'
    application.busy = True
    assert application.video_hint_key() == 'tip_video_busy'
    application.busy = False
    application.table.selection_set(row)
    application.selection_changed()
    content = window
    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)
    assert application.language in LANGUAGES and application.extended.get()
    # The version and platform sit in the footer; the header's right end is
    # the player's corner, which waits for the online service.
    assert application.version_label.cget('text').endswith(('Windows version', 'Linux version'))
    assert application.version_label.master is application.tagline.master
    assert application.header.itemcget(application.player_name, 'text') == application.tr('account_not_signed')
    assert str(application.sign_in_button.cget('state')) == 'disabled'
    assert application.help_button.winfo_manager() == 'pack'
    # The update button shows a dot and names what is new in its hint; the
    # option to look at start-up is on by default and saved.
    assert application.check_at_startup.get() and application.preferences()['startup_update_check'] is True
    plain_image = str(application.update_button.cget('image'))
    application.apply_update_news(True, None, True, {'local': 1, 'latest': 2, 'newer': True, 'error': None})
    assert str(application.update_button.cget('image')) != plain_image
    assert application.update_tip().startswith(application.tr('update_news_base', version=2))
    application.apply_update_news(True, None, True, {'local': 2, 'latest': 2, 'newer': False, 'error': None})
    assert str(application.update_button.cget('image')) == plain_image
    assert application.update_tip() == application.tr('tip_check_updates')
    toplevels = lambda: [w for w in window.winfo_children() if w.winfo_class() == 'Toplevel']
    before_help = len(toplevels())
    application.show_help()
    application.show_help()   # a second click raises the same page
    assert len(toplevels()) == before_help + 1
    toplevels()[-1].destroy()
    # With the service on, the help window offers a free-text report.
    with patch_gui('SENDING_AVAILABLE', True):
        application.show_help()
    labels = [w.cget('text') for w in descendants(toplevels()[-1]) if w.winfo_class() == 'TButton']
    assert application.tr('report_title') in labels and application.tr('help_guides') in labels, labels
    toplevels()[-1].destroy()
    # Stop offers exactly two ways to stop; closing the dialog changes nothing.
    def when_open(action):
        # The dialog is modal: act once it holds the grab.
        def poll():
            if window.grab_current() is not None:
                action()
            else:
                window.after(20, poll)
        window.after(20, poll)
    def dialog_buttons():
        return [w for w in descendants(window.grab_current()) if w.winfo_class() == 'TButton']
    for index, expected in ((0, 'now'), (1, 'wait')):
        when_open(lambda index=index: dialog_buttons()[index].invoke())
        assert application.stop_dialog() == expected
    when_open(lambda: window.grab_current().destroy())
    assert application.stop_dialog() is None
    # A report shows what is sent and needs a message when nothing else says what is wrong.
    def write_and_send():
        dialog = window.grab_current()
        send = next(w for w in descendants(dialog) if w.winfo_class() == 'TButton'
                    and w.cget('text') == application.tr('report_send'))
        assert 'disabled' in send.state(), 'a free-text report needs its message'
        entry = [w for w in descendants(dialog) if w.winfo_class() == 'Text'][-1]
        entry.insert('1.0', 'The menu overlaps  ')
        dialog.update()
        assert 'disabled' not in send.state()
        send.invoke()
    when_open(write_and_send)
    assert application.report_dialog('manual', {}) == 'The menu overlaps'
    context = {'game': {'system': 'snes', 'identity': 'ab' * 32, 'title': 'Mario'}, 'error': 'Build failed',
               'log': 'a\nb', 'report': {'status': 'experimental'}}
    when_open(lambda: next(w for w in descendants(window.grab_current()) if w.winfo_class() == 'TButton'
                                  and w.cget('text') == application.tr('report_send')).invoke())
    assert application.report_dialog('conversion', context) == '', 'an error says enough: the message is optional'
    when_open(lambda: window.grab_current().destroy())
    assert application.report_dialog('conversion', context) is None
    # The portrait is a link once signed in.
    assert application.header.tag_bind('portrait', '<Button-1>')
    application.render_player({'account': {'email': 'pat@example.test'}, 'profile': {'pseudonym': 'Pat'},
                               'board': {'you': {'rank': 3, 'total': 42, 'pending': 2}}})
    assert application.header.itemcget(application.player_name, 'text') == 'Pat'
    assert application.header.itemcget(application.player_score, 'text') == (
        application.tr('account_points', points=42, rank=3) + '\n' + application.tr('account_pending', count=2))
    # RR coins beside the points, the chosen title under the pseudonym.
    application.render_player({'account': {'email': 'pat@example.test'}, 'board': {'you': {'rank': 3, 'total': 42}},
                               'profile': {'pseudonym': 'Pat', 'coins': {'earned': 30, 'spent': 10, 'balance': 20},
                                           'title': {'id': 'explorer', 'name': {'en': 'Explorer', 'fr': 'Explorateur'}}}})
    assert application.header.itemcget(application.player_title, 'text') == 'Explorer'
    assert application.header.itemcget(application.player_score, 'text') == (
        application.tr('account_points', points=42, rank=3) + ' · ' + application.tr('account_coins', coins=20))
    application.layout_header()
    assert (application.header.coords(application.player_name)[1] < application.header.coords(application.player_title)[1]
            < application.header.coords(application.player_score)[1])
    # The RR coin shop's equipped items: a frame larger than the 44 px
    # portrait, a styled name (one item per letter), the pin, a header theme.
    from PIL import Image
    import io
    from retrorecomp.gui import frame_side, PORTRAIT_SIZE
    ring = io.BytesIO()
    Image.new('RGBA', (256, 256), (40, 90, 230, 255)).save(ring, 'PNG')
    shop = {'name_gradient': {'id': 'name_gradient', 'slot': 'name_style',
                              'data': {'style': 'gradient', 'colors': ['#ffd24a', '#ff9a1f']}},
            'pin_gold': {'id': 'pin_gold', 'slot': 'pin', 'data': {'tier': 'gold', 'color': '#ffd24a'}},
            'header_neon': {'id': 'header_neon', 'slot': 'header_theme',
                            'data': {'theme': 'neon', 'colors': ['#1a0b33', '#3a0f5c', '#ff3fd2']}},
            'frame_gold': {'id': 'frame_gold', 'slot': 'frame', 'data': {'image': '/media/frames/frame_gold.webp',
                                                                          'hole': 0.646}}}
    application.render_player({'account': {'email': 'pat@example.test'}, 'board': {'you': {'rank': 3, 'total': 42}},
                               'profile': {'pseudonym': 'Pat', 'title': {'id': 'explorer', 'name': {'en': 'Explorer'}},
                                           'equipped': {'name_style': 'name_gradient', 'pin': 'pin_gold',
                                                        'header_theme': 'header_neon', 'frame': 'frame_gold'}},
                               'shop': shop, 'frame': ring.getvalue()})
    application.layout_header()
    assert application.portrait.width() == frame_side(0.646) > PORTRAIT_SIZE
    assert len([item for item in application.header.find_withtag('player_extra')
                if application.header.type(item) == 'text']) == 3
    assert application.header.itemcget(application.player_name, 'fill') == ''
    application.paint_background(application.header)
    assert application.header.find_withtag('header_theme') and application.header.cget('bg') == '#1a0b33'
    # The badge beside the name, a first place's one with its mark (top_badges, 26 October 2026),
    # and the invitation to choose a pseudonym while the server generated it.
    shop['badge_snes'] = {'id': 'badge_snes', 'slot': 'badge', 'data': {'console': 'snes', 'label': 'SNES', 'color': '#7a5cff'}}
    application.render_player({'account': {'email': 'pat@example.test'}, 'board': {'you': {'rank': 1, 'total': 42}},
                               'profile': {'pseudonym': 'RetroPlayer_123456', 'pseudonym_chosen': False,
                                           'equipped': {'badges': ['badge_snes']}, 'top_badges': ['badge_snes']},
                               'shop': shop})
    application.layout_header()
    badge = application.header.find_withtag('player_badge')
    assert any(application.header.type(item) == 'text' and application.header.itemcget(item, 'text') == '1' for item in badge)
    assert application.header.bbox('player_badge')[2] < application.header.bbox(application.player_name)[0]
    assert application.header.itemcget(application.player_score, 'text').endswith(application.tr('account_pseudonym_hint'))
    application.render_player({'account': {'email': 'pat@example.test'}, 'profile': {'pseudonym': 'Pat',
                               'equipped': {'badges': ['badge_snes']}}, 'shop': shop})
    application.layout_header()
    assert not any(application.header.itemcget(item, 'text') == '1' for item in application.header.find_withtag('player_badge')
                   if application.header.type(item) == 'text'), 'a bought badge has no mark'
    assert application.tr('account_pseudonym_hint') not in application.header.itemcget(application.player_score, 'text')
    assert application.header.tag_bind('player', '<Button-3>') and application.header.tag_bind('portrait', '<Button-3>')
    # Back to the window: no reading before the start-up one, then at most every PLAYER_REFRESH.
    from retrorecomp import online
    with patch.object(application, 'refresh_player') as reread, patch_gui('SENDING_AVAILABLE', True),             patch('retrorecomp.online.account', return_value={'email': 'pat@example.test'}):
        # A clock of its own (seconds): the last reading started at 1000.
        application.player_refreshing = False
        application.player_checked = 1000.0
        application.focus_player(now=1000.0)
        application.focus_player(now=1014.0)
        assert reread.call_count == 0
        application.site_opened = 1005.0   # a page of the site opened after that reading
        application.focus_player(now=1014.0)
        assert reread.call_count == 0, 'not before 15 s'
        application.focus_player(now=1015.0)
        assert reread.call_count == 1, 'a page of the site opened from here: read again 15 s later'
        application.site_opened = -1.0
        application.focus_player(now=1000.0 + online.PLAYER_REFRESH - 1)
        assert reread.call_count == 1
        application.focus_player(now=1000.0 + online.PLAYER_REFRESH)
        assert reread.call_count == 2
    application.player_checked = None
    # After a send, the first reading started after it logs the converted games waiting for their reward, once.
    queued = {'profile': {'conversions': {'queued': 120, 'queued_days': 3}}}
    with patch.object(application.messages, 'put') as put:
        application.report_queued = application.player_generation + 1
        application.log_queued(queued, application.player_generation)   # started before the send
        application.log_queued(queued, application.player_generation + 1)
        application.log_queued(queued, application.player_generation + 1)
        wait = application.tr('conversions_wait_days', days='3')
        assert put.call_args_list == [((('log', application.tr('conversions_queued', count='120', wait=wait)),),)], put.call_args_list
        application.report_queued = application.player_generation + 1
        application.log_queued({'profile': {'conversions': {'queued': 1, 'queued_days': 1}}}, application.player_generation + 1)
        assert put.call_args.args[0][1] == application.tr('conversions_queued_one',
                                                          wait=application.tr('conversions_wait_day')), put.call_args
    application.report_queued = None
    # Without the catalog (offline, older server): the plain corner.
    application.render_player({'account': {'email': 'pat@example.test'}, 'profile': {'pseudonym': 'Pat',
                               'equipped': {'name_style': 'name_gradient', 'frame': 'frame_gold'}}})
    application.layout_header()
    application.paint_background(application.header)
    assert application.portrait.width() == PORTRAIT_SIZE
    assert not application.header.find_withtag('player_extra')
    assert not application.header.find_withtag('header_theme')
    application.render_player(None)
    assert application.header.itemcget(application.player_title, 'text') == ''
    assert application.header.itemcget(application.player_name, 'text') == application.tr('account_not_signed')
    initial_tags = application.icon_tags.get()
    assert application.preferences()['icon_tags'] == initial_tags
    initial_deep = application.gb_deep_validation.get()
    assert application.preferences()['gb_deep_validation'] == initial_deep
    initial_md_scan = application.scan_level['md'].get()
    assert application.preferences()['console_scan'].get('md', {}).get('level', 'standard') == initial_md_scan
    application.show_options()
    options_panel = application.options_panel
    # Three columns side by side, no tabs (6 December 2026): the shared settings, then box art, firmware, the account and disk
    # space, then the machines, whose list picks the page of one (one page per profile, built from it, so a new machine needs
    # no edit here).
    assert not [w for w in descendants(options_panel) if w.winfo_class() == 'TNotebook']
    first_column, second_column, third_column = application.options_columns
    window.update()
    assert first_column.winfo_rootx() < second_column.winfo_rootx() < third_column.winfo_rootx()
    assert application.covers_frame.master is second_column and application.firmware_frame.master is second_column
    assert application.custom_output_control.master is first_column
    picker = application.options_console_picker
    assert str(picker).startswith(str(third_column))
    titles = [application.tr(key) for _, key, _ in application.options_console_pages]
    assert list(picker.cget('values')) == titles == sorted(titles, key=str.casefold)
    assert sorted(system for system, _, _ in application.options_console_pages) == sorted(profile.id for profile in PROFILES)
    shown = [frame for _, _, frame in application.options_console_pages if frame.winfo_manager()]
    assert len(shown) == 1
    neo_geo = [system for system, _, _ in application.options_console_pages].index('ng')
    application.show_console_page(neo_geo)
    window.update_idletasks()
    assert picker.get() == application.tr('options_ng')
    assert [frame.winfo_manager() for _, _, frame in application.options_console_pages].count('pack') == 1
    assert application.options_console_pages[neo_geo][2].winfo_manager() == 'pack'
    # A machine's page is built when it is first shown (27 November 2026: building all of them made Options slow to open):
    # the Neo Geo's (shown here) is, the others are empty frames until then, the first one too until the Consoles tab is shown.
    built = [index for index, (_, _, frame) in enumerate(application.options_console_pages) if frame.winfo_children()]
    assert neo_geo in built and len(built) <= 2, built       # only the pages shown so far (the opening one, then this one)
    for index in range(len(application.options_console_pages)):
        application.build_console_page(index)      # the checks below reach every machine's page
    assert all(frame.winfo_children() for _, _, frame in application.options_console_pages)
    # The search that fills every machine's firmware paths from one folder lives in Common, in its own section (its dialog
    # is not opened here), and no longer beside the machine list.
    assert application.firmware_search_button.cget('text') == application.tr('firmware_search')
    assert application.firmware_search_button.winfo_manager() == 'pack'
    assert application.firmware_search_button.master.master is application.firmware_frame      # on a line with its « i »
    assert application.firmware_frame.cget('text') == application.tr('options_firmware')
    assert application.firmware_explain.note_text() == application.tr('firmware_search_explain')
    assert sum(1 for w in descendants(application.options_panel) if w.winfo_class() == 'TButton'
               and w.cget('text') == application.tr('firmware_search')) == 1
    assert application.account_status.get() == application.tr('account_coming')
    assert not application.account_sync.winfo_manager() and not application.account_rewards.winfo_manager()
    # Signed in: the balance, the title, the site's titles and the two shared-base options.
    signed = {'email': 'pat@example.test', 'service': 'https://example.test', 'token': 'rr1_' + 'a' * 43}
    with patch_gui('SENDING_AVAILABLE', True), patch('retrorecomp.online.account', return_value=signed):
        application.player = {'profile': {'coins': {'balance': 20}, 'title': {'name': {'en': 'Explorer'}}}}
        application.update_account_options()
        assert application.account_sync.winfo_manager() == 'pack' == application.account_rewards.winfo_manager()
        assert application.account_balance.get() == (application.tr('account_balance', coins=20) + ' · '
                                                     + application.tr('account_title', title='Explorer'))
        sync_boxes = application.account_sync.winfo_children()
        # Only sending belongs to the account; using the published base is a Common option.
        assert [box.cget('text') for box in sync_boxes] == [application.tr('send_after_batch')]
        assert application.preferences()['use_shared_base'] and application.preferences()['send_after_batch']
        sync_boxes[0].invoke()
        assert application.preferences()['send_after_batch'] is False
        sync_boxes[0].invoke()
    application.player = {}
    application.update_account_options()
    assert not application.account_sync.winfo_manager()
    assert application.preferences()['ng_bios'] == application.ng_bios.get()
    assert set(application.feedback_paths) >= {'sms','gg','gb','nes','md','snes','ng'}
    before_feedback=application.feedback_paths['sms'].get()
    application.feedback_paths['sms'].set(str(fixtures.name))
    assert application.preferences()['feedback_paths']['sms'] == str(fixtures.name)
    application.feedback_paths['sms'].set(before_feedback)
    assert set(application.feedback_import_buttons) == set(application.feedback_paths)
    report = dict(files=1,games=1,updated_games=1,observations=3,invalid_files=0,bytes=192)
    with patch('retrorecomp.feedback.import_saved_feedback',return_value=report) as recover:
        application.feedback_import_buttons['sms'].invoke()
        deadline = time.monotonic()+5
        while application.feedback_importing and time.monotonic()<deadline:
            window.update()
            time.sleep(.01)
        assert not application.feedback_importing
        assert recover.call_args.args[0] == 'sms'
        assert application.feedback_status['sms'].get() == application.tr('feedback_import_summary',**report,kib=192/1024)
        assert str(application.feedback_import_buttons['sms'].cget('state')) == 'normal'
    # Options › Common › Disk space: measured off Tk, removed only once confirmed.
    from retrorecomp.build_cleanup import Project
    assert application.disk_frame.cget('text') == application.tr('options_disk_space')
    megabyte = 1048576
    leftovers = [Project(Path(fixtures.name) / 'gb_A_0123456789ab_9150f87d', 'gb', 300 * megabyte),
                 Project(Path(fixtures.name) / 'nes_B_0123456789ab_1b0c621a_ntsc', 'nes', 2048 * megabyte),
                 Project(Path(fixtures.name) / 'sms_C_00000000_0123456789ab', 'sms', 5 * megabyte, in_use=True)]
    freed = {'removed': 2, 'freed': 2348 * megabyte, 'kept': 0, 'kept_bytes': 0, 'errors': []}
    def settle(condition):
        deadline = time.monotonic() + 10
        while not condition() and time.monotonic() < deadline:
            window.update()
            time.sleep(.01)
        assert condition()
    with patch('retrorecomp.build_cleanup.leftover_projects', return_value=leftovers), \
            patch('retrorecomp.build_cleanup.remove_projects', return_value=freed) as remove, \
            patch('tkinter.messagebox.askyesno', side_effect=[False, True]) as ask:
        application.measure_disk_space()
        settle(lambda: application.disk_state['phase'] == 'measured')
        assert application.size_text(2348 * megabyte) == '2.3 GB'
        assert application.disk_button.cget('text') == application.tr('disk_space_free_size', size='2.3 GB')
        assert str(application.disk_button.cget('state')) == 'normal'
        assert application.disk_status.get() == (application.tr('disk_space_found', count=2, size='2.3 GB') + ' ' +
                                                 application.tr('disk_space_in_use', count=1, size='5 MB'))
        application.disk_button.invoke()                      # declined: nothing removed
        assert not remove.called and not application.busy
        application.disk_button.invoke()
        assert '2.3 GB' in ask.call_args.args[1]
        settle(lambda: not application.busy)
        assert list(remove.call_args.args[0]) == leftovers[:2]   # never the folder in use
        assert application.disk_status.get() == application.tr('disk_space_done', size='2.3 GB', count=2)
        assert str(application.disk_button.cget('state')) == 'disabled'
        assert str(application.start_button.cget('state')) == 'normal'
        application.language = 'fr'
        assert application.size_text(2348 * megabyte) == '2,3 Go'
        application.language = 'en'
    # The second action: build tools and caches, only for a packaged installation.
    from retrorecomp.build_cleanup import ToolFolder
    installation = Path(fixtures.name) / 'installation'
    tool_folders = [ToolFolder(installation / 'datas/tools', 380 * megabyte),
                    ToolFolder(installation / '.deps', 700 * megabyte),
                    ToolFolder(installation / '.build', 20 * megabyte)]
    tools_removed = {'removed': 3, 'freed': 1100 * megabyte, 'kept': 0, 'kept_bytes': 0, 'errors': []}
    application.measure_tool_space()                       # sources: the section stays hidden
    settle(lambda: application.tools_state['phase'] == 'unavailable')
    assert not application.tools_row.winfo_manager()
    with patch('retrorecomp.build_cleanup.managed_root', return_value=installation), \
            patch('retrorecomp.build_cleanup.tool_folders', return_value=tool_folders), \
            patch('retrorecomp.build_cleanup.remove_tool_folders', return_value=tools_removed) as remove_tools, \
            patch('retrorecomp.build_cleanup.leftover_projects', return_value=[]), \
            patch('tkinter.messagebox.askyesno', side_effect=[False, True]) as ask:
        application.measure_tool_space()
        settle(lambda: application.tools_state['phase'] == 'measured')
        assert application.tools_row.winfo_manager()
        assert application.tools_button.cget('text') == application.tr('tools_space_remove_size', size='1.1 GB')
        assert application.tools_status.get() == application.tr('tools_space_found', size='1.1 GB')
        assert str(application.tools_button.cget('state')) == 'normal'
        application.tools_button.invoke()                  # declined: nothing removed
        assert not remove_tools.called and not application.busy
        application.tools_button.invoke()
        assert '1.1 GB' in ask.call_args.args[1]
        settle(lambda: not application.busy)
        assert remove_tools.call_args.args[0] == installation
        assert application.tools_status.get() == application.tr('tools_space_done', size='1.1 GB')
        assert str(application.tools_button.cget('state')) == 'disabled'
        assert str(application.start_button.cget('state')) == 'normal'
    application.measure_tool_space()
    settle(lambda: application.tools_state['phase'] == 'unavailable')
    assert set(application.cover_accounts) == {'screenscraper', 'thegamesdb', 'igdb', 'arcadeitalia'}
    assert not application.cover_3d.get()
    application.gb_deep_control.invoke()
    assert application.preferences()['gb_deep_validation'] != initial_deep
    application.gb_deep_control.invoke()
    assert application.preferences()['gb_deep_validation'] == initial_deep
    application.scan_level['md'].set('thorough' if initial_md_scan != 'thorough' else 'quick')
    assert application.preferences()['console_scan']['md']['level'] != initial_md_scan
    application.scan_level['md'].set(initial_md_scan)
    assert application.preferences()['console_scan'].get('md', {}).get('level', 'standard') == initial_md_scan
    # Games converted at once per console: empty follows the shared value; a bad entry is refused.
    initial_ng_jobs = application.scan_jobs['ng'].get()
    application.scan_jobs['ng'].set('2')
    assert application.preferences()['console_jobs']['ng'] == 2
    # No fixed cap since 1.11.0 (64f1515a): an entry above what this PC may run at once is refused.
    from retrorecomp.core_budget import max_conversions
    too_many = max_conversions() + 1
    application.scan_jobs['ng'].set(str(too_many))
    try:
        application.preferences()
        raise AssertionError(f'{too_many} concurrent games must be refused')
    except ValueError:
        pass
    application.scan_jobs['ng'].set('')
    assert 'ng' not in application.preferences()['console_jobs']
    application.scan_jobs['ng'].set(initial_ng_jobs)
    application.icon_tags_control.invoke()
    assert application.preferences()['icon_tags'] != initial_tags
    application.icon_tags_control.invoke()
    assert application.preferences()['icon_tags'] == initial_tags
    application.set_controls(False)
    assert str(application.gb_deep_control.cget('state')) == 'disabled'
    application.set_controls(True)
    assert str(application.gb_deep_control.cget('state')) == 'normal'
    with patch_gui('save_preferences'):
        application.close_options()
    assert application.options_panel is None
    assert len(application.tooltips) >= 10
    # The queue/collection switch stays first with one width; each view brings
    # its own buttons, and the knowledge menu stays in both.
    toolbar_slaves = lambda: application.toolbar.pack_slaves()
    switch_width = application.compiled_button.cget('width')
    assert toolbar_slaves()[0] is application.compiled_button
    assert application.queue_actions.winfo_manager() and not application.collection_actions.winfo_manager()
    with patch('retrorecomp.compiled_games_view.CompiledGamesView.scan'):
        application.toggle_compiled_games()
    window.update_idletasks()
    assert toolbar_slaves()[0] is application.compiled_button
    assert application.compiled_button.cget('text') == application.tr('conversion_queue')
    assert application.compiled_button.cget('width') == switch_width
    # Play game of the collection: a picture only, light on the plain button (3 December 2026), its name kept as text.
    play = application.compiled_view.play_button
    assert str(play.cget('compound')) == 'image' and play.cget('text') == application.tr('play')
    assert str(play.cget('style')) == 'Toolbar.TButton' and str(application.compiled_button.cget('compound')) == 'image'
    assert application.collection_actions.winfo_manager() and not application.queue_actions.winfo_manager()
    assert application.knowledge_button in toolbar_slaves()
    # Front-end and Multiplayer stand apart in the middle of the bar, in their own frame, left of the rarely used ones.
    assert application.toolbar_centre in toolbar_slaves()
    assert application.front_end_button.master is application.multiplayer_button.master is application.toolbar_centre
    window.update_idletasks()
    left, middle, right = (button.winfo_rootx() for button in (application.front_end_button,       # Front-end first (20 Nov)
                                                               application.multiplayer_button, application.knowledge_button))
    assert left < middle < right
    assert application.collection_actions.winfo_rootx() < left
    # The buttons that became pictures keep their text for the screen reader, and their hints.
    for button in (application.options_button, application.knowledge_button, application.front_end_button,
                   application.report_button, application.multiplayer_button, *application.new_paths_buttons):
        assert str(button.cget('compound')) == 'image', button
    application.compiled_view.show_log('first line\nsecond line\nthird line ' + 'x' * 200)
    assert application.compiled_view.log_text.get().splitlines()[0] == 'second line'
    assert len(application.compiled_view.log_text.get().splitlines()[1]) == 150
    application.compiled_view.clear_log()
    assert not application.compiled_view.log_label.winfo_manager()
    # Compiled Games: each game's level in stars, and the games nobody finished at the Thorough level yet.
    from retrorecomp.compiled_games_view import EXPLORE, stars
    view = application.compiled_view
    assert view.table['columns'][3] == 'level' and stars('extended') == '★★☆' and stars('') == ''
    assert view.states['values'][EXPLORE] == application.tr('games_to_explore')
    view.explored = {'games': {}, 'explorer': 60, 'depth': {'extended': 20, 'thorough': 40}}
    view.explored_at = time.monotonic()   # just read: not asked again
    view.states.current(EXPLORE)
    view.render()
    assert view.status.get().startswith(application.tr('explore_status', count=len(view.rows), coins=60)[:8])
    view.states.current(0)
    view.render()
    application.toggle_compiled_games()
    window.update_idletasks()
    assert toolbar_slaves()[0] is application.compiled_button
    assert application.compiled_button.cget('text') == application.tr('compiled_games')
    assert application.queue_actions.winfo_manager() and not application.collection_actions.winfo_manager()
    assert application.knowledge_button in toolbar_slaves()
    # Discoveries are counted before choosing a file; nothing new means a
    # message only, never a save dialog or an import.
    omitted = dict(already_known=2, missing_rom=0, unqualified=1, ram_without_rom_source=0)
    with patch('tkinter.messagebox.showinfo') as info, \
            patch('tkinter.filedialog.asksaveasfilename') as save:
        application.knowledge_done(('collect', dict(games=0, consoles={}, discoveries=0, omitted=omitted)), None)
        assert info.called and not save.called
    with patch.object(application, 'achievement', return_value=False) as card, \
            patch('tkinter.filedialog.asksaveasfilename') as save:
        application.knowledge_done(('collect', dict(games=2, consoles={'md': 2}, discoveries=9, omitted=omitted)), None)
        assert card.call_args.args[0] == 9 and not save.called
    # The closing card opens, animates and cancels.
    from retrorecomp.compiled_games import Game
    shown = [Game(str(Path(fixtures.name) / f'Shown{n}.exe'), 'gb', f'{n:02x}' * 32, f'Shown {n}', status='new_hints', hints=14)
             for n in range(3)]
    window.after(400, lambda: next(w for w in window.winfo_children() if isinstance(w, tk.Toplevel)).destroy())
    assert application.closing_card(shown) is None
    # Closing offers it when games have new paths; the button counts them.
    from retrorecomp.compiled_games import Game
    fresh = [Game(str(Path(fixtures.name) / 'New.exe'), 'gb', 'b' * 64, 'New paths', status='new_hints')]
    with patch.object(application.compiled_inventory, 'snapshot', return_value=fresh), \
            patch('retrorecomp.compiled_games.refresh_changed', return_value=0):
        application.update_new_paths()
        assert application.new_paths_buttons and all(
            str(b.cget('state')) == 'normal' and '(1)' in b.cget('text') for b in application.new_paths_buttons)
        with patch.object(application, 'closing_card', return_value=None):
            assert application.offer_closing_card() is True and not application.closing_checked
        with patch.object(application, 'closing_card', return_value='skip'):
            assert application.offer_closing_card() is False
        with patch.object(application, 'closing_card', return_value='recompile'), \
                patch.object(application, 'reconvert_games') as reconvert:
            assert application.offer_closing_card() is True
            assert reconvert.call_args.args[0] == fresh and application.close_when_idle
        with patch.object(application, 'closing_card', return_value='send'), \
                patch.object(application, 'send_knowledge') as send:
            application.closing_checked = False
            assert application.offer_closing_card() is True and send.call_args.kwargs == {'closing': True}
    # Sending: only games not yet sent with the account, after the card.
    application.closing_send = False
    pending = dict(games=1, consoles={'gb': 1}, discoveries=4, observations={}, titles={}, payload={})
    with patch('retrorecomp.online.pending', return_value=pending), \
            patch.object(application, 'achievement', return_value=True) as card, \
            patch.object(application, 'knowledge_task') as task:
        application.knowledge_done(('send_collect', dict(games=1)), None)
        assert card.call_args.args[0] == 4 and card.call_args.args[2] == application.tr('knowledge_send_action')
        assert task.called
    with patch('retrorecomp.online.pending', return_value=dict(pending, games=0)), \
            patch('tkinter.messagebox.showinfo') as info, patch.object(application, 'achievement') as card:
        application.knowledge_done(('send_collect', dict(games=0)), None)
        assert info.call_args.args[1] == application.tr('knowledge_send_none') and not card.called
    with patch('tkinter.messagebox.showinfo') as info:
        application.knowledge_done(('sent', {'error': application.tr('online_unreachable')}), None)
        assert info.call_args.args[1] == application.tr('online_unreachable')
    # The sign-in dialog opens on the e-mail step and cancels.
    window.after(400, lambda: next(w for w in window.winfo_children() if isinstance(w, tk.Toplevel)).destroy())
    assert application.sign_in_dialog() is False
    application.closing_checked = application.closing_after_recompile = application.close_when_idle = False
    if application.collection_visible:
        application.toggle_compiled_games()
    application.update_new_paths()
    assert all(str(b.cget('state')) == 'disabled' for b in application.new_paths_buttons)
    with patch('tkinter.messagebox.showinfo') as info, patch.object(application, 'achievement') as card:
        application.knowledge_done(('preview', (Path('shared.rrknowledge'),
                                                dict(games=0, discoveries=0, consoles={}))), None)
        assert info.called and not card.called
    application.show_library()                  # Game memory: the Knowledge menu's fourth entry
    panel = next(widget for widget in window.winfo_children() if isinstance(widget, tk.Toplevel))
    panel.withdraw()
    table = next(widget for widget in descendants(panel) if widget.winfo_class() == "Treeview")
    # Game Memory intentionally loads one console asynchronously. Its first
    # page must not parse the entire GB/Neo Geo libraries just to open a dialog.
    from retrorecomp.memory_view import summaries
    expected=len(summaries('sms')[0])
    deadline=time.monotonic()+10
    while len(table.get_children())!=expected and time.monotonic()<deadline:
        window.update();time.sleep(.01)
    assert len(table.get_children())==expected
    old_output = application.output.get()
    with tempfile.TemporaryDirectory() as folder, patch_gui('save_preferences') as save:
        application.output.set(folder)
        application.language_name.set('Français')
        application.change_language()
        assert save.call_args.args[0]['language'] == 'fr'
        assert not (Path(folder)/'datas').exists()
        assert application.table.heading('title', 'text') == application.tr('game')
        application.language_name.set('English')
        application.change_language()
        assert save.call_args.args[0]['language'] == 'en'
    application.output.set(old_output)
    # Exercise the real selection-to-worker mapping without building fixtures.
    for count in (1, 2):
        selected=list(application.table.get_children())[:count]
        application.table.selection_set(selected);application.selection_changed()
        assert str(application.selected_button.cget('state'))=='normal'
        expected=[application.items[row].path for row in selected]
        def selected_batch(items, output, *, on_event, **kwargs):
            assert [item.path for item in items]==expected
            # No service here: no shared paths, and the two options never reach the compilers.
            assert kwargs['shared_paths']=={} and not {'use_shared_base','send_after_batch'}&set(kwargs)
            games=[]
            for index,item in enumerate(items):
                on_event('start',index,item.title)
                result={'status':'current','title':item.title,'executable':str(Path(fixtures.name)/'not-run.exe')}
                games.append(result);on_event('result',index,result)
            return dict(games=games,succeeded=0,current=len(items),existing=0,unrecognized=0,
                        skipped=0,failed=0,duplicates=0,pending=0)
        with patch_gui('convert_batch',side_effect=selected_batch), patch_gui('save_preferences'):
            application.selected_button.invoke()
            deadline=time.monotonic()+5
            while application.busy and time.monotonic()<deadline:
                window.update();time.sleep(.01)
            assert not application.busy
            assert application.active_rows==selected, (application.active_rows, selected, application.status.get())
            assert all(application.row_status[row]=='current' for row in selected)
    application.show_options()
    for index in range(len(application.options_console_pages)):
        application.build_console_page(index)       # the machine pages are built when shown: every one, for the checks below
    assert set(application.level_timings) == {system for system, _, _ in application.options_console_pages}
    for language in (*LANGUAGES[1:], 'en'):
        application.language = language
        application.refresh_language()
        assert application.start_button.cget('text') == application.tr('start_all_word')
        assert application.selected_button.cget('text') == application.tr('start_word')
        assert len(application.items) == before
        assert application.options_button.cget('text') == application.tr('options')
        assert application.options_console_picker.get() == application.tr(
            application.options_console_pages[application.options_console_index][1])
        # The time per game at the chosen level follows the language, and names the reference PC.
        assert application.level_timings, 'no level estimate in the Options'
        # A machine the converter offers has a row (tests/test_time_estimates.py); a developer-only one may have none yet and shows nothing.
        for console, timing in application.level_timings.items():
            known = time_estimates.game_time(console) is not None
            assert timing.get() == application.level_estimate_text(console) and (reference in timing.get() if known else timing.get() == ''), (language, console)
        common_page = application.options_panel
        frames = {w.cget('text') for w in descendants(common_page) if w.winfo_class() == 'TLabelframe'}
        assert {application.tr('options_firmware'), application.tr('options_account'), application.tr('options_boxart'),
                application.tr('options_disk_space')} <= frames, frames
        assert application.firmware_explain.note_text() == application.tr('firmware_search_explain'), language
        # « Box art not found »: on by default, its checkbox in the Box art section, in every language.
        boxes = {w.cget('text') for w in descendants(common_page) if w.winfo_class() == 'TCheckbutton'}
        assert application.ask_missing_cover.get() is True and application.tr('cover_ask_option') in boxes, language
        assert application.compiled_button.cget('text') == application.tr('compiled_games')
        assert application.knowledge_button.cget('text') == application.tr('knowledge') + ' ▾'
        # Front-end: its button left of Knowledge, and the two start options of Common, the second greyed while the
        # first is off.
        assert application.front_end_button.cget('text') == application.tr('front_end')
        assert application.tr('start_front_end') in boxes and application.tr('start_front_end_fullscreen') in boxes
        first, second = application.start_front_end_controls
        assert application.start_front_end.get() is False and second.instate(['disabled']), language
        # Every text button keeps its hover hint in every language (keys given, not looked up by text).
        hints = {id(hint.widget): hint.text() for hint in application.tooltips}
        for widget, key in ((application.credits_button, 'tip_credits'), (application.update_button, 'tip_check_updates')):
            assert hints.get(id(widget)) and hints[id(widget)] == application.tr(key), (language, key)
        # The buttons that show only their picture start their hint with their name.
        for widget, name, key in ((application.options_button, 'options', 'tip_options'),
                                  (application.knowledge_button, 'knowledge', 'tip_knowledge'),
                                  (application.front_end_button, 'front_end', 'tip_front_end'),
                                  (application.multiplayer_button, 'mp_title', 'tip_multiplayer'),
                                  (application.report_button, 'report_title', 'tip_report_problem'),
                                  (application.add_roms_button, 'add_roms', 'tip_add_roms'),
                                  (application.start_button, 'start', 'tip_start'),
                                  (application.selected_button, 'start_selected', 'tip_start_selected'),
                                  (application.stop_button, 'stop', 'tip_stop'),
                                  (application.retry_button, 'retry', 'tip_retry'),
                                  (application.video_label, 'video_timing', 'tip_video_timing'),
                                  (application.compiled_button, 'compiled_games', 'tip_compiled_games')):
            assert hints.get(id(widget)) == application.tr(name).rstrip('…') + '\n' + application.tr(key), (language, key)
            # the four big buttons of the left panel also show a word, drawn under their picture (sheet 01 C)
            panel_word = {application.start_button: ('start_all_word', 'convert_fan'), application.selected_button: ('start_word', 'convert_one'),
                          application.stop_button: ('stop', 'stop'), application.retry_button: ('retry_word', 'retry_failed')}.get(widget)
            assert widget.cget('text').removesuffix(' ▾') == application.tr(panel_word[0] if panel_word else name), (language, name, widget.cget('text'))     # the accessible name follows the language
            assert str(widget.cget('compound')) == 'image', (language, name)
            if panel_word:      # its picture was drawn again with the word of this language
                assert widget.cget('image')[0] == str(application.button_images[(panel_word[1], 'panel')][0]), language
        new_paths = application.new_paths_buttons[0]
        assert hints[id(new_paths)] == application.tr('recompile_new_paths', count=application.new_paths_count) + '\n' \
            + application.tr('tip_recompile_new_paths'), language
        window.update_idletasks()
        assert (application.frames.get(), application.passes.get()) == initial_tuning
    application.close_options()
    panel.destroy()
    print("PASS: eight languages, platform label, extended default, hover hints, batch queue, duplicates, library; size", window.geometry())
    for line in UNANSWERED:
        print('  dialog answered by the check, never shown:', line)
    window.destroy()
    fixtures.cleanup()



def plain_smoke():
    """Rounded corners off (Options, preference `rounded_corners`, read at start): the same window with the plain skin. It
    opens, Options and its machine pages, the collection and the Multiplayer window build, and no picture is drawn for a
    shape (27 November 2026)."""
    from retrorecomp.gui import Application
    from retrorecomp.rounded_skin import skin_of
    root = tk.Tk()
    root.withdraw()
    try:
        application = Application(root)
        skin = skin_of(root)
        assert skin.plain and not application.rounded_corners.get()
        root.update_idletasks()
        application.show_options()
        assert application.rounded_corners_control.cget('text') == application.tr('rounded_corners')
        assert application.rounded_corners_note.note_text() == application.tr('rounded_corners_note')
        for index in range(len(application.options_console_pages)):
            application.build_console_page(index)
        root.update_idletasks()
        application.close_options()
        application.toggle_compiled_games()
        root.update_idletasks()
        application.toggle_compiled_games()
        view = application.show_multiplayer()
        root.update_idletasks()
        if view is not None and hasattr(view, 'close'):
            view.close()
        root.update_idletasks()
        assert skin.pictures == 0 and not skin.images, skin.pictures
        application.show_options()
        application.rounded_corners_control.invoke()                 # on again: saved and applied to the open window at once
        root.update_idletasks()
        assert application.preferences()['rounded_corners'] is True and not skin.plain and skin.images
        application.rounded_corners_control.invoke()                 # and off again, live
        root.update_idletasks()
        assert skin.plain and not skin.images
        application.close_options()
        print('PASS: rounded corners off: the window, Options, the collection and Multiplayer, no shape picture')
    finally:
        root.destroy()

tk.Tk.mainloop = smoke
with tempfile.TemporaryDirectory() as queue_folder, \
        patch_gui('data_directory',return_value=Path(queue_folder)), \
        patch('retrorecomp.compiled_games.data_directory',return_value=Path(queue_folder)), \
        patch_gui('load_preferences', return_value={'language': 'en', 'system_mode': 'auto'}), \
        patch_gui('load_cover_settings', side_effect=cover_defaults), \
        patch_gui('save_cover_settings'), \
        patch_gui('save_preferences'):
    launch()
with tempfile.TemporaryDirectory() as queue_folder, \
        patch_gui('data_directory',return_value=Path(queue_folder)), \
        patch('retrorecomp.compiled_games.data_directory',return_value=Path(queue_folder)), \
        patch_gui('load_preferences', return_value={'language': 'en', 'system_mode': 'auto', 'rounded_corners': False}), \
        patch_gui('load_cover_settings', side_effect=cover_defaults), \
        patch_gui('save_cover_settings'), \
        patch_gui('save_preferences'):
    plain_smoke()
