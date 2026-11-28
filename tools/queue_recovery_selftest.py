"""Close/reopen the real hidden converter around an interrupted authored queue."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from queue import Empty
import time
from unittest.mock import patch
from tkinter import messagebox

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from retrorecomp.batch import BatchItem
from retrorecomp.gui import Application
from retrorecomp.queue_state import BatchJournal
from tools.gui_patching import patch_gui, keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


def main():
    # Nobody answers a dialog here: one that opens fails the check at once instead of waiting forever (a modal box is a
    # native window, the invisible-window rule cannot hide it).
    for name in ('showinfo', 'showwarning', 'showerror', 'askyesno', 'askokcancel', 'askyesnocancel', 'askquestion',
                 'askretrycancel'):
        patch.object(messagebox, name, side_effect=AssertionError(f'a dialog opened: messagebox.{name}')).start()
    with tempfile.TemporaryDirectory(prefix='rr-queue-ui-') as temporary:
        root=Path(temporary).resolve();data=root/'datas'
        items=[BatchItem(root/f'Authored {i}.sms',f'Authored {i}',system='sms',sha256=str(i)*64,size=8192)
               for i in range(2)]
        journal=BatchJournal.create(data/'pending-batches',items,root/'Games')
        journal.result(0,{'status':'success'});journal.close() # model process exit without finish
        with patch_gui('data_directory',return_value=data), \
                patch_gui('load_preferences',return_value={}), \
                patch_gui('save_preferences'):
            for reopening in range(3):
                window=tk.Tk();window.withdraw();application=Application(window)
                try:
                    restored=application.restore_queue()
                    if reopening<2:
                        assert restored and list(application.items.values())==[items[1]],reopening
                        assert application.output.get()==str(root/'Games')
                        assert not application.busy and not application.running_jobs
                        window.update_idletasks()
                        if reopening==1:
                            application.table.selection_set(application.table.get_children())
                            application.remove_selected();assert not application.items
                    else:assert not restored and not application.items
                finally:application.close()
        assert not any(root.glob('*.sms')), 'Recovery must not create or read a source ROM'
        journal=BatchJournal.create(data/'pending-batches',items,root/'Games');journal.close()
        # The shared base is off: with it on, the worker first downloads and applies the online base (network, minutes),
        # which this check of the queue is not about.
        with patch_gui('data_directory',return_value=data), \
                patch_gui('load_preferences',return_value={'use_shared_base':False}), \
                patch_gui('save_preferences'):
            window=tk.Tk();window.withdraw();application=Application(window)
            try:
                assert application.restore_queue()
                application.table.selection_set(application.table.get_children()[0])
                def convert(selected,*args,on_event,**kwargs):
                    assert selected==[items[0]]
                    on_event('result',0,{'status':'current'})
                    return {'pending':0,'games':[]}
                # The conversion is a stand-in: the build tools are not needed, and a checkout without them would
                # otherwise ask to install them in a modal dialog (28 November 2026: the check hung on a scratch tree).
                with patch_gui('convert_batch',side_effect=convert), \
                        patch.object(Application,'ensure_build_tools',return_value=True):
                    application.start(selected=True)
                    deadline=time.monotonic()+10
                    while True:
                        try:event=application.messages.get(timeout=0.2)
                        except Empty:
                            if time.monotonic()>deadline:raise AssertionError('Selected recovery worker did not finish')
                            continue
                        assert event[0]!='fatal',event
                        if event[0]=='done':break
                assert application.recovered_batch.pending_items()==[items[1]]
            finally:
                # A failed check above leaves the window busy: closing would then ask how to stop in a modal dialog
                # nobody can answer on a hidden window, and the test would wait forever instead of failing.
                application.busy=False;application.close()
            window=tk.Tk();window.withdraw();application=Application(window)
            try:
                assert application.restore_queue() and list(application.items.values())==[items[1]]
                application.clear()
            finally:application.close()
            window=tk.Tk();window.withdraw();application=Application(window)
            try:assert not application.restore_queue()
            finally:application.close()
    print('PASS: interrupted rows survive fresh Tk windows; selected-only resume retains other rows; remove/clear stay retired; no real conversion starts.')


if __name__=='__main__':main()
