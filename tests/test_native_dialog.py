"""The system's dialog for the window's pickers (retrorecomp/native_dialog.py): a test never shows one.

The Windows test builds the real Explorer dialog object, reads its options back and releases it (nothing appears); the
rest is the command lines of zenity and kdialog and the rule that a test run never opens a dialog."""
import ctypes
import os
import sys
import tempfile
import unittest

from retrorecomp import native_dialog


class NativeDialogTests(unittest.TestCase):
    def test_a_test_run_never_opens_a_dialog(self):
        self.assertFalse(native_dialog.available())
        self.assertEqual(native_dialog.pick('folder', 'x', os.getcwd()), {'available': False, 'paths': []})
        self.assertEqual(native_dialog.pick('nothing'), {'available': False, 'paths': []})

    def test_the_file_types_are_the_patterns_then_everything(self):
        self.assertEqual(native_dialog.filter_pairs(['*.nes', '*.zip'], 'Everything'), [('*.nes *.zip', '*.nes;*.zip'), ('Everything', '*.*')])
        self.assertEqual(native_dialog.filter_pairs([]), [('All files', '*.*')])

    def test_zenity_and_kdialog_get_the_same_question(self):
        zenity = native_dialog.linux_command('zenity', 'folder', 'Choose', '/home/a', [], False, 'All')
        self.assertEqual(zenity, ['zenity', '--file-selection', '--directory', '--title=Choose', '--filename=/home/a/'])
        files = native_dialog.linux_command('zenity', 'files', 'Roms', '/r', ['*.nes'], True, 'All')
        self.assertIn('--multiple', files)
        self.assertIn('--file-filter=*.nes | *.nes', files)
        kde = native_dialog.linux_command('kdialog', 'files', 'Roms', '/r', ['*.nes'], True, 'All')
        self.assertEqual(kde, ['kdialog', '--title', 'Roms', '--multiple', '--separate-output', '--getopenfilename', '/r/', '*.nes *'])
        self.assertEqual(native_dialog.linux_command('kdialog', 'folder', '', '', [], False, 'All'), ['kdialog', '--getexistingdirectory', '.'])

    @unittest.skipUnless(sys.platform == 'win32', 'the Explorer dialog')
    def test_the_explorer_dialog_is_built_with_the_folder_options_and_never_shown(self):
        import ctypes
        folder = tempfile.gettempdir()
        dialog, keep = native_dialog.make_dialog('folder', 'Choose a folder', folder, native_dialog.filter_pairs([]), False)
        try:
            options = ctypes.c_uint32()
            self.assertEqual(native_dialog._method(dialog, native_dialog._GET_OPTIONS, ctypes.POINTER(ctypes.c_uint32))(ctypes.byref(options)), 0)
            self.assertTrue(options.value & native_dialog.FOS_PICKFOLDERS, 'a folder dialog')
            self.assertTrue(options.value & native_dialog.FOS_FORCEFILESYSTEM)
            self.assertFalse(options.value & native_dialog.FOS_ALLOWMULTISELECT)
        finally:
            native_dialog._release(dialog)
        dialog, keep = native_dialog.make_dialog('files', 'Choose ROMs', folder, native_dialog.filter_pairs(['*.nes']), True)
        try:
            options = ctypes.c_uint32()
            native_dialog._method(dialog, native_dialog._GET_OPTIONS, ctypes.POINTER(ctypes.c_uint32))(ctypes.byref(options))
            self.assertFalse(options.value & native_dialog.FOS_PICKFOLDERS)
            self.assertTrue(options.value & native_dialog.FOS_ALLOWMULTISELECT, 'several files')
            self.assertTrue(options.value & native_dialog.FOS_FILEMUSTEXIST)
        finally:
            native_dialog._release(dialog)

    @unittest.skipUnless(sys.platform == 'win32', 'the Explorer dialog')
    def test_a_shell_item_gives_back_its_file_system_path(self):
        # what the dialog hands back (IShellItem.GetDisplayName) read through the same vtable calls
        folder = os.path.realpath(tempfile.gettempdir())
        item = native_dialog._shell_item(folder)
        self.assertIsNotNone(item)
        try:
            self.assertEqual(os.path.normcase(os.path.realpath(native_dialog._item_path(item))), os.path.normcase(folder))
        finally:
            native_dialog._release(item)

    def test_the_colour_dialog_reads_every_answer_and_never_opens_in_a_test(self):
        self.assertEqual(native_dialog.pick_colour('#112233', 'Accent'), {'available': False, 'colour': ''})
        for answer, colour in (('#1a2b3c\n', '#1A2B3C'), ('#11aa22bb33cc', '#112233'), ('rgb(26,43,60)', '#1A2B3C'),
                               ('rgba(26, 43, 60, 0.5)', '#1A2B3C'), ('', None), ('rgb(300,0,0)', None), ('#12345', None)):
            self.assertEqual(native_dialog.colour_of(answer), colour, answer)
        self.assertEqual(native_dialog.linux_colour_command('zenity', '#112233', 'Accent'),
                         ['zenity', '--color-selection', '--color=#112233', '--title=Accent'])
        self.assertEqual(native_dialog.linux_colour_command('kdialog', '#112233', ''), ['kdialog', '--getcolor', '--default', '#112233'])
        dialog = native_dialog.colour_dialog('#112233', 0)
        self.assertEqual(dialog.rgbResult, 0x332211, 'COLORREF is 0x00BBGGRR')
        self.assertEqual(dialog.lStructSize, ctypes.sizeof(native_dialog._ChooseColour))

    @unittest.skipUnless(sys.platform == 'win32', 'the Explorer dialog')
    def test_a_network_path_makes_a_shell_item_or_none_never_an_error(self):
        # a path of a server that does not answer is no reason to fail: the dialog opens where it can
        self.assertIsNone(native_dialog._shell_item('\\\\no-such-server.invalid\\share'))


if __name__ == '__main__':
    unittest.main()
