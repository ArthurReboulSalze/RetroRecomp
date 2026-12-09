"""The sign-in dialog (Arthur, 7 December 2026): no pseudonym field next to the e-mailed code. The sign-in sends none; a new
account, or one whose name the server generated, is asked for one once, after signing in (pseudonym_dialog); an account with a
chosen name signs in without the question. Asking only a new account at the code step would tell a stranger whether an address
already has an account. The real window is built withdrawn, its data in a temporary folder; the service is never reached."""
import tkinter as tk
from tkinter import ttk
from unittest.mock import Mock, patch

from retrorecomp import online
from tests.test_toolbar import ToolbarWindow, all_widgets
from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # this module maps real windows: transparent, Arthur works at this PC


class SignInDialog(ToolbarWindow):
    def run_dialog(self, chosen):
        """Drive the dialog to its end: e-mail and terms, Send the code, the code, Sign in. Returns (what the dialog returned,
        the Entry fields shown at the code step, the sign-in call's arguments)."""
        app, root = self.app, self.root
        root.deiconify()                  # a transient dialog is shown only while its main window is (kept transparent)
        root.geometry('1100x800+0+0')
        root.update()
        app.pseudonym_dialog = Mock()
        app.refresh_player = Mock()
        answer = {'service': 'https://example.test', 'token': 'rr1_test', 'email': 'p@example.test',
                  'pseudonym': 'RetroPlayer_123456' if not chosen else 'Pat', 'pseudonym_chosen': chosen}
        seen = {}

        def dialog():                           # the sign-in window: the one toplevel with entry fields (tooltips have none)
            return next((widget for widget in root.winfo_children() if isinstance(widget, tk.Toplevel) and widget.winfo_exists()
                         and widget.winfo_ismapped() and fields(widget)), None)

        def fields(window):
            return [widget for widget in all_widgets(window) if isinstance(widget, ttk.Entry) and widget.winfo_manager()]

        def primary(window):                    # Send the code, then Sign in: the same button, by its words
            words = {app.tr('signin_send_code'), app.tr('signin_submit')}
            return next(widget for widget in all_widgets(window)
                        if isinstance(widget, ttk.Button) and str(widget.cget('text')) in words)

        def first_step():
            window = dialog()
            if window is None:
                root.after(50, first_step)
                return
            email = fields(window)[0]
            email.delete(0, 'end')
            email.insert(0, 'p@example.test')
            next(widget for widget in all_widgets(window) if isinstance(widget, ttk.Checkbutton)).invoke()   # the terms
            primary(window).invoke()
            root.after(50, code_step)

        def code_step():
            window = dialog()
            shown = fields(window)
            if len(shown) < 2:                       # the code field shows once the code was sent (a thread, then a poll)
                root.after(50, code_step)
                return
            seen['fields'] = len(shown)
            shown[1].insert(0, '123456')
            primary(window).invoke()

        with patch.object(online, 'request_code') as request_code, \
                patch.object(online, 'sign_in', return_value=answer) as sign_in, \
                patch.object(online, 'account', return_value=None):
            root.after(50, first_step)
            root.after(15000, lambda: dialog() and dialog().destroy())   # never hangs: a stuck dialog closes, the test fails
            signed = app.sign_in_dialog()
            for _ in range(3):
                root.update()
        request_code.assert_called_once()
        sign_in.assert_called_once()
        return signed, seen.get('fields'), sign_in.call_args

    def test_a_new_account_is_asked_its_pseudonym_once_after_signing_in(self):
        signed, fields, call = self.run_dialog(chosen=False)
        self.assertTrue(signed)
        self.assertEqual(fields, 2)                                       # the e-mail and the code: no pseudonym field
        self.assertNotIn('pseudonym', call.kwargs)                        # none sent: the server generates one
        self.assertEqual(len(call.args), 3)
        self.app.pseudonym_dialog.assert_called_once_with()               # then asked, once

    def test_an_account_with_a_chosen_name_is_not_asked(self):
        signed, fields, call = self.run_dialog(chosen=True)
        self.assertTrue(signed)
        self.assertEqual(fields, 2)
        self.assertNotIn('pseudonym', call.kwargs)
        self.app.pseudonym_dialog.assert_not_called()
