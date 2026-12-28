"""The system's own dialog to choose a folder or files, for the window's pickers, and a colour, for the custom theme.

The window (gui/) draws a picker of its own, but it only knows what the program can list itself: no network place of
Windows (a NAS reached by \\\\server\\share), none of what a file manager adds. The system's dialog knows them all, so the window asks
the converter for it first (the bridge's `native_pick`) and keeps its own picker for where there is none.

- Windows: the Explorer dialog (IFileOpenDialog, through ctypes: no new package), folder or file mode, with the
  network places in its tree, an owner window when the window gives its handle.
- Linux: zenity, else kdialog, when one is installed. One that fails to open is not a player who cancelled: the next is
  tried, then `available` is false. `close_open` ends one that never came to the front.
- Elsewhere, or when the dialog cannot be created: `available` is false and the window's own picker is shown.

Nothing here runs in a test: `running_tests()` makes `pick` answer "not available" (a test of the plumbing builds the
dialog and reads it back, never shows it)."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
from ctypes import wintypes

from . import paths

# IFileDialog options (shobjidl.h)
FOS_NOCHANGEDIR = 0x8
FOS_PICKFOLDERS = 0x20
FOS_FORCEFILESYSTEM = 0x40
FOS_ALLOWMULTISELECT = 0x200
FOS_PATHMUSTEXIST = 0x800
FOS_FILEMUSTEXIST = 0x1000
FOS_NODEREFERENCELINKS = 0x100000
SIGDN_FILESYSPATH = 0x80058000
ERROR_CANCELLED = 0x800704C7

CLSID_FILE_OPEN_DIALOG = '{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}'
IID_FILE_OPEN_DIALOG = '{D57C7288-D4AD-4768-BE02-9D969532D960}'
IID_SHELL_ITEM = '{43826D1E-E718-42EE-BC55-A1E261C37BFE}'

# vtable slots (IUnknown takes 0..2)
_SHOW, _SET_FILE_TYPES, _SET_FILE_TYPE_INDEX, _SET_OPTIONS, _GET_OPTIONS = 3, 4, 5, 9, 10
_SET_DEFAULT_FOLDER, _SET_FOLDER, _SET_TITLE, _GET_RESULT, _GET_RESULTS = 11, 12, 17, 20, 27
_ITEM_DISPLAY_NAME = 5
_ARRAY_COUNT, _ARRAY_ITEM = 7, 8


def available() -> bool:
    """True when a dialog of the system can be tried here (not whether one exists on this Linux)."""
    return not paths.running_tests() and (sys.platform == 'win32' or bool(_linux_tool()))


def filter_pairs(patterns, all_files='All files') -> list[tuple[str, str]]:
    """The file types of a dialog for patterns like ['*.nes', '*.zip']: the files asked for, then every file."""
    suffixes = [pattern for pattern in patterns if isinstance(pattern, str) and pattern.startswith('*.')]
    pairs = [(' '.join(suffixes), ';'.join(suffixes))] if suffixes else []
    pairs.append((all_files, '*.*'))
    return pairs


def pick(kind: str, title: str = '', start: str = '', patterns=(), multiple: bool = False, owner: int = 0,
         all_files: str = 'All files', shortcuts: bool = False) -> dict:
    """Ask the player for a folder (`kind` 'folder') or files ('files'). The answer: {'available': False} when there is no
    dialog to show, else {'available': True, 'paths': [...]} (empty when the player cancelled). `shortcuts`: Windows gives the
    shortcut chosen, not the file it points to."""
    if kind not in ('folder', 'files') or not available():
        return {'available': False, 'paths': []}
    start = start if isinstance(start, str) and os.path.isdir(start) else ''
    try:
        if sys.platform == 'win32':
            chosen = _windows(kind, title, start, filter_pairs(patterns, all_files), multiple, int(owner or 0), shortcuts)
        else:
            chosen = _linux(kind, title, start, patterns, multiple, all_files)
    except Exception:  # a broken COM call or a tool that failed to start: the window's own picker takes over
        return {'available': False, 'paths': []}
    if chosen is None:
        return {'available': False, 'paths': []}
    return {'available': True, 'paths': chosen}


def pick_colour(colour: str = '', title: str = '', owner: int = 0) -> dict:
    """Ask the player for a colour, starting from `colour` ('#RRGGBB'): Windows' ChooseColor, else zenity or kdialog. The
    answer: {'available': False} when there is no dialog, else {'available': True, 'colour': '#RRGGBB'} ('' when cancelled)."""
    if not available():
        return {'available': False, 'colour': ''}
    start = colour_of(colour) or '#D4A737'
    try:
        if sys.platform == 'win32':
            chosen = _windows_colour(start, int(owner or 0))
        else:
            answer = _linux_ask(lambda tool: linux_colour_command(tool, start, title))
            if answer is None:
                return {'available': False, 'colour': ''}
            chosen = colour_of(answer)
    except Exception:  # a dialog that failed to start: the hex field only
        return {'available': False, 'colour': ''}
    return {'available': True, 'colour': chosen or ''}


def colour_of(text: str) -> str | None:
    """A colour as the dialogs answer it, as '#RRGGBB': '#1a2b3c', '#11aa22bb33cc' (older zenity), 'rgb(26,43,60)' or
    'rgba(26,43,60,1)'; None when it is none of them."""
    text = text.strip() if isinstance(text, str) else ''
    if text.startswith('rgb'):
        parts = text[text.find('(') + 1:text.rfind(')')].split(',')[:3]
        try:
            channels = [round(float(part)) for part in parts]
        except ValueError:
            return None
        return '#%02X%02X%02X' % tuple(channels) if len(channels) == 3 and all(0 <= c <= 255 for c in channels) else None
    digits = text.lstrip('#')
    if not digits or any(c not in '0123456789abcdefABCDEF' for c in digits):
        return None
    if len(digits) == 12:
        digits = digits[0:2] + digits[4:6] + digits[8:10]
    return '#' + digits.upper() if len(digits) == 6 else None


def linux_colour_command(tool: str, colour: str, title: str) -> list[str]:
    """The command line of zenity or kdialog for a colour."""
    if tool == 'zenity':
        return ['zenity', '--color-selection', f'--color={colour}'] + ([f'--title={title}'] if title else [])
    return ['kdialog'] + (['--title', title] if title else []) + ['--getcolor', '--default', colour]


class _ChooseColour(ctypes.Structure):
    # CHOOSECOLORW (commdlg.h)
    _fields_ = [('lStructSize', wintypes.DWORD), ('hwndOwner', wintypes.HWND), ('hInstance', wintypes.HWND),
                ('rgbResult', wintypes.DWORD), ('lpCustColors', ctypes.POINTER(wintypes.DWORD)), ('Flags', wintypes.DWORD),
                ('lCustData', wintypes.LPARAM), ('lpfnHook', ctypes.c_void_p), ('lpTemplateName', wintypes.LPCWSTR)]


CC_RGBINIT, CC_FULLOPEN = 0x1, 0x2
_custom_colours = (wintypes.DWORD * 16)(*([0xffffff] * 16))  # the dialog's 16 custom boxes, kept for the session


def colour_dialog(colour: str, owner: int) -> _ChooseColour:
    """The CHOOSECOLORW the dialog is shown with (COLORREF is 0x00BBGGRR)."""
    value = int(colour.lstrip('#'), 16)
    dialog = _ChooseColour()
    dialog.lStructSize = ctypes.sizeof(_ChooseColour)
    dialog.hwndOwner = owner or None
    dialog.rgbResult = ((value & 0xff) << 16) | (value & 0xff00) | ((value >> 16) & 0xff)
    dialog.lpCustColors = ctypes.cast(_custom_colours, ctypes.POINTER(wintypes.DWORD))
    dialog.Flags = CC_RGBINIT | CC_FULLOPEN
    return dialog


def _windows_colour(colour: str, owner: int) -> str:
    dialog = colour_dialog(colour, owner)
    choose = ctypes.windll.comdlg32.ChooseColorW
    choose.argtypes = [ctypes.POINTER(_ChooseColour)]
    choose.restype = wintypes.BOOL
    if not choose(ctypes.byref(dialog)):
        return ''  # cancelled
    value = dialog.rgbResult
    return '#%02X%02X%02X' % (value & 0xff, (value >> 8) & 0xff, (value >> 16) & 0xff)


# --- Windows ---------------------------------------------------------------------------------------------------------

class _Guid(ctypes.Structure):
    _fields_ = [('a', ctypes.c_uint32), ('b', ctypes.c_uint16), ('c', ctypes.c_uint16), ('d', ctypes.c_ubyte * 8)]


def _guid(text: str) -> _Guid:
    import uuid
    value = uuid.UUID(text)
    return _Guid(value.time_low, value.time_mid, value.time_hi_version, (ctypes.c_ubyte * 8)(*value.bytes[8:]))


class _FilterSpec(ctypes.Structure):
    _fields_ = [('name', wintypes.LPCWSTR), ('spec', wintypes.LPCWSTR)]


def _method(pointer, slot: int, *types):
    """A COM interface's method by vtable slot: a function taking the interface then `types`, returning the HRESULT."""
    table = ctypes.cast(ctypes.cast(pointer, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    prototype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)
    function = prototype(table[slot])
    return lambda *arguments: function(pointer, *arguments) & 0xFFFFFFFF


def _release(pointer) -> None:
    if pointer and pointer.value:
        _method(pointer, 2)()


def _shell_item(path: str):
    """The shell's item for a folder (None when it cannot be made, say a path that no longer exists)."""
    item = ctypes.c_void_p()
    iid = _guid(IID_SHELL_ITEM)
    ctypes.windll.ole32.CoInitializeEx(None, 2)  # the shell wants COM started on the thread (a second call is harmless)
    ctypes.windll.shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(_Guid),
                                                                  ctypes.POINTER(ctypes.c_void_p)]
    ctypes.windll.shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
    if ctypes.windll.shell32.SHCreateItemFromParsingName(path, None, ctypes.byref(iid), ctypes.byref(item)) < 0:
        return None
    return item


def _item_path(item) -> str:
    text = ctypes.c_void_p()
    if _method(item, _ITEM_DISPLAY_NAME, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(SIGDN_FILESYSPATH, ctypes.byref(text)):
        return ''
    try:
        return ctypes.wstring_at(text.value) if text.value else ''
    finally:
        ctypes.windll.ole32.CoTaskMemFree(ctypes.c_void_p(text.value))


def make_dialog(kind: str, title: str, start: str, types, multiple: bool, shortcuts: bool = False):
    """The open dialog, set up and not shown: (interface pointer, the filter specs kept alive until it is released)."""
    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, 2)  # apartment; S_FALSE or "already another mode" are fine for a dialog
    dialog = ctypes.c_void_p()
    clsid, iid = _guid(CLSID_FILE_OPEN_DIALOG), _guid(IID_FILE_OPEN_DIALOG)
    ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_Guid), ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Guid),
                                       ctypes.POINTER(ctypes.c_void_p)]
    ole32.CoCreateInstance.restype = ctypes.c_long
    result = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1 | 4, ctypes.byref(iid), ctypes.byref(dialog))  # in-proc | local
    if result < 0 or not dialog.value:
        raise OSError(f'CoCreateInstance: {result & 0xFFFFFFFF:#x}')
    options = ctypes.c_uint32()
    _method(dialog, _GET_OPTIONS, ctypes.POINTER(ctypes.c_uint32))(ctypes.byref(options))
    flags = options.value | FOS_FORCEFILESYSTEM | FOS_NOCHANGEDIR | FOS_PATHMUSTEXIST
    flags |= FOS_PICKFOLDERS if kind == 'folder' else FOS_FILEMUSTEXIST
    if multiple and kind != 'folder':
        flags |= FOS_ALLOWMULTISELECT
    if shortcuts:
        flags |= FOS_NODEREFERENCELINKS
    _method(dialog, _SET_OPTIONS, ctypes.c_uint32)(flags)
    if title:
        _method(dialog, _SET_TITLE, wintypes.LPCWSTR)(title)
    keep = []
    if kind != 'folder' and types:
        specs = (_FilterSpec * len(types))(*[_FilterSpec(name, spec) for name, spec in types])
        keep.append(specs)
        _method(dialog, _SET_FILE_TYPES, ctypes.c_uint32, ctypes.POINTER(_FilterSpec))(len(types), specs)
        _method(dialog, _SET_FILE_TYPE_INDEX, ctypes.c_uint32)(1)
    if start:
        folder = _shell_item(start)
        if folder:
            _method(dialog, _SET_FOLDER, ctypes.c_void_p)(folder)
            _release(folder)
    return dialog, keep


def _windows(kind: str, title: str, start: str, types, multiple: bool, owner: int, shortcuts: bool = False) -> list[str]:
    dialog, _keep = make_dialog(kind, title, start, types, multiple, shortcuts)
    try:
        shown = _method(dialog, _SHOW, ctypes.c_void_p)(owner or None)
        if shown == ERROR_CANCELLED:
            return []
        if shown:
            raise OSError(f'Show: {shown:#x}')
        found = []
        if multiple and kind != 'folder':
            array = ctypes.c_void_p()
            _method(dialog, _GET_RESULTS, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(array))
            count = ctypes.c_uint32()
            _method(array, _ARRAY_COUNT, ctypes.POINTER(ctypes.c_uint32))(ctypes.byref(count))
            for index in range(count.value):
                item = ctypes.c_void_p()
                _method(array, _ARRAY_ITEM, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(index, ctypes.byref(item))
                found.append(_item_path(item))
                _release(item)
            _release(array)
        else:
            item = ctypes.c_void_p()
            _method(dialog, _GET_RESULT, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(item))
            found.append(_item_path(item))
            _release(item)
        return [path for path in found if path]
    finally:
        _release(dialog)


# --- Linux -----------------------------------------------------------------------------------------------------------

LINUX_TOOLS = ('zenity', 'kdialog')
# Both leave 1 when the player cancels, and also when they cannot open the display: a real cancel takes longer than this.
CANCELLED, TOO_FAST = 1, 0.3
_open_lock = threading.Lock()
_open_dialog: subprocess.Popen | None = None
_closed_by_us = False


def _linux_tools() -> list[str]:
    return [tool for tool in LINUX_TOOLS if shutil.which(tool)]


def _linux_tool() -> str | None:
    return next(iter(_linux_tools()), None)


def tool_failed(code: int, seconds: float, words: str) -> bool:
    """Whether a dialog that left with `code` failed to open, instead of being cancelled: any code but 0 and 1, or a 1 that
    came at once with something on stderr."""
    return code not in (0, CANCELLED) or (code == CANCELLED and seconds < TOO_FAST and bool(words.strip()))


def close_open() -> bool:
    """End the dialog that is open (Linux): it may sit behind the window, or never have come. True when there was one."""
    global _closed_by_us
    with _open_lock:
        if _open_dialog is None:
            return False
        _closed_by_us = True
        _open_dialog.terminate()
        return True


def _linux_ask(command_for) -> str | None:
    """What the first dialog that works printed: '' when the player cancelled, None when none could open."""
    global _open_dialog, _closed_by_us
    for tool in _linux_tools():
        began = time.monotonic()
        try:
            with _open_lock:
                running = subprocess.Popen(command_for(tool), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           text=True, encoding=sys.getfilesystemencoding(), errors='surrogateescape')
                _open_dialog, _closed_by_us = running, False
        except OSError as error:
            print(f'{tool} did not start: {error}', file=sys.stderr)
            continue
        try:
            output, words = running.communicate(timeout=3600)
        except subprocess.TimeoutExpired:
            running.kill()
            running.communicate()
            return ''
        finally:
            with _open_lock:
                _open_dialog, closed = None, _closed_by_us
        if closed:
            return ''
        if running.returncode == 0:
            return output
        if not tool_failed(running.returncode, time.monotonic() - began, words):
            return ''
        print(f'{tool} could not open its dialog (code {running.returncode}): {words.strip()[-400:]}'.encode('ascii', 'replace').decode(),
              file=sys.stderr)
    return None


def linux_command(tool: str, kind: str, title: str, start: str, patterns, multiple: bool, all_files: str) -> list[str]:
    """The command line of zenity or kdialog for the same question."""
    suffixes = [pattern for pattern in patterns if isinstance(pattern, str) and pattern.startswith('*.')]
    folder = start.rstrip('/') + '/' if start else ''
    if tool == 'zenity':
        command = ['zenity', '--file-selection']
        if kind == 'folder':
            command.append('--directory')
        if multiple and kind != 'folder':
            command += ['--multiple', '--separator=\n']
        if title:
            command.append(f'--title={title}')
        if folder:
            command.append(f'--filename={folder}')
        if kind != 'folder' and suffixes:
            command.append('--file-filter=' + ' '.join(suffixes) + ' | ' + ' '.join(suffixes))
            command.append(f'--file-filter={all_files} | *')
        return command
    command = ['kdialog']
    if title:
        command += ['--title', title]
    if kind == 'folder':
        return command + ['--getexistingdirectory', folder or '.']
    if multiple:
        command += ['--multiple', '--separate-output']
    return command + ['--getopenfilename', folder or '.', ' '.join(suffixes + ['*']) if suffixes else '*']


def _linux(kind: str, title: str, start: str, patterns, multiple: bool, all_files: str):
    answer = _linux_ask(lambda tool: linux_command(tool, kind, title, start, patterns, multiple, all_files))
    return None if answer is None else [line for line in answer.split('\n') if line.strip()]
