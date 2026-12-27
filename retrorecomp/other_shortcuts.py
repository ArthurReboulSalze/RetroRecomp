"""What the player chose for « Other » (other_programs.py): a program, or the shortcut of one, read once.

- Windows: an `.exe`, `.com`, `.bat` or `.cmd`; a `.lnk`, whose program, arguments, folder and icon are copied (IShellLink, nothing is resolved or
  searched); a `.url`, when it is a game launcher's address (other_programs.LINKS).
- Linux: an executable file (a program, an AppImage, a script), or a `.desktop`, whose Exec, Path and Icon are copied.

A shortcut is never kept: what it pointed to is. The icon comes as a PNG (`icon`), None where the program has none."""
from __future__ import annotations

import configparser
import ctypes
from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path, PureWindowsPath
import re
import shlex
import shutil

from .other_programs import FILE, LINK, Refused, WINDOWS_PROGRAMS, file_allowed, link_allowed

MOST_TEXT = 256 * 1024
ICON_SIDE = 256
PICTURES = ('PNG', 'JPEG', 'WEBP', 'BMP', 'ICO')
MOST_BYTES, MOST_PIXELS = 8 << 20, 16 << 20         # the bounds of the box art's reader (artwork.py)


@dataclass(frozen=True)
class Choice:
    """What is started, and what the card shows of it at first."""
    name: str
    kind: str
    target: str
    arguments: str = ''
    folder: str = ''
    icon: bytes | None = None


def patterns() -> list:
    """The files the file window lists first; none on Linux, where a program's name says nothing."""
    return [f'*{suffix}' for suffix in ('.exe', '.lnk', '.url', '.bat', '.cmd')] if os.name == 'nt' else []


def read(path) -> Choice:
    """The program of a file the player chose. Refused says why there is none."""
    path = Path(path)
    if not path.is_absolute() or not path.is_file():
        raise Refused('other_not_program')
    try:
        return _windows(path) if os.name == 'nt' else _linux(path)
    except OSError:
        raise Refused('other_not_program') from None


def _ini(path, section) -> dict:
    """The entries of `[section]`, their names in lower case."""
    with path.open('rb') as file:
        raw = file.read(MOST_TEXT)
    text = raw.decode('utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig', 'replace')
    parser = configparser.RawConfigParser(strict=False, delimiters=('=',), comment_prefixes=('#', ';'), empty_lines_in_values=False)
    try:
        parser.read_string(text)
        return dict(parser[section])
    except (configparser.Error, KeyError):
        raise Refused('other_not_program') from None


# --- Windows ---------------------------------------------------------------------------------------------------------

def _windows(path) -> Choice:
    suffix = path.suffix.lower()
    if suffix == '.url':
        fields = _ini(path, 'InternetShortcut')
        address = fields.get('url', '').strip()
        if not link_allowed(address):
            raise Refused('other_not_launcher')
        index = fields.get('iconindex', '0').strip()
        return Choice(path.stem, LINK, address, icon=icon(fields.get('iconfile', '').strip(), int(index) if re.fullmatch(r'-?\d{1,6}', index) else 0))
    if suffix == '.lnk':
        link = read_link(path)
        target = link['target']
        if not target or re.search(r'\\windows\\installer\\\{', target, re.IGNORECASE):
            raise Refused('other_no_file')          # a store app, or an « advertised » shortcut
        if target.lower().endswith('.url') and os.path.isfile(target):
            return _windows(Path(target))           # a shortcut to a launcher's own
        if PureWindowsPath(target).suffix.lower() in WINDOWS_PROGRAMS and not os.path.isfile(target):
            raise Refused('other_no_file')
        if PureWindowsPath(target).suffix.lower() not in WINDOWS_PROGRAMS or not file_allowed(target, 'windows'):
            raise Refused('other_not_program')
        folder = link['folder'] if PureWindowsPath(link['folder']).is_absolute() else ''
        picture = icon(link['icon'], link['index']) if link['icon'] else None
        return Choice(path.stem, FILE, target, link['arguments'].strip(), folder, picture or icon(target))
    if suffix not in WINDOWS_PROGRAMS or not file_allowed(str(path), 'windows'):
        raise Refused('other_not_program')
    return Choice(path.stem, FILE, str(path), icon=icon(str(path)))


CLSID_LINK, IID_LINK = '{00021401-0000-0000-C000-000000000046}', '{000214F9-0000-0000-C000-000000000046}'
IID_PERSIST_FILE = '{0000010B-0000-0000-C000-000000000046}'
_QUERY, _GET_PATH, _GET_FOLDER, _GET_ARGUMENTS, _GET_ICON, _LOAD = 0, 3, 8, 10, 16, 5


def shell_link():
    """An empty shortcut of the shell and its file side, both to be released."""
    from .native_dialog import _guid, _method, _release
    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, 2)
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    clsid, iid, persist = _guid(CLSID_LINK), _guid(IID_LINK), _guid(IID_PERSIST_FILE)
    if ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(link)) < 0 or not link.value:
        raise OSError('no shell link')
    if _method(link, _QUERY, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(ctypes.byref(persist), ctypes.byref(file)) & 0x80000000:
        _release(link)
        raise OSError('no shell link file')
    return link, file


def expanded(text) -> str:
    """`%NAME%` replaced as Windows does, and nothing else: `$NAME`, `$$` and `%%` are the text's own (os.path.expandvars reads them too)."""
    room = ctypes.create_unicode_buffer(32768)
    expand = ctypes.WinDLL('kernel32').ExpandEnvironmentStringsW
    expand.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    return room.value if 0 < expand(text, room, len(room)) <= len(room) else text


def read_link(path) -> dict:
    """The program, arguments, folder and icon of a `.lnk`, as it holds them: nothing is searched for one that moved."""
    from .native_dialog import _method, _release
    try:
        link, file = shell_link()
    except OSError:
        raise Refused('other_not_program') from None
    try:
        if _method(file, _LOAD, ctypes.c_wchar_p, ctypes.c_uint32)(str(path), 0):
            raise Refused('other_not_program')
        text, index = ctypes.create_unicode_buffer(32768), ctypes.c_int()

        def said(slot, *before_and_after):
            text.value = ''
            types = [ctypes.c_wchar_p, ctypes.c_int, *(kind for kind, _ in before_and_after)]
            failed = _method(link, slot, *types)(text, len(text), *(value for _, value in before_and_after)) & 0x80000000
            return '' if failed else expanded(text.value)
        return {'target': said(_GET_PATH, (ctypes.c_void_p, None), (ctypes.c_uint32, 0)), 'folder': said(_GET_FOLDER),
                'arguments': said(_GET_ARGUMENTS), 'icon': said(_GET_ICON, (ctypes.POINTER(ctypes.c_int), ctypes.byref(index))), 'index': index.value}
    finally:
        _release(file)
        _release(link)


class _BitmapHeader(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('width', ctypes.c_int32), ('height', ctypes.c_int32), ('planes', ctypes.c_uint16), ('bits', ctypes.c_uint16),
                ('compression', ctypes.c_uint32), ('image', ctypes.c_uint32), ('x', ctypes.c_int32), ('y', ctypes.c_int32), ('used', ctypes.c_uint32),
                ('important', ctypes.c_uint32)]


def icon(path, index=0) -> bytes | None:
    """The icon a Windows program, library or `.ico` holds, drawn at ICON_SIDE, as a PNG; None when it has none."""
    if os.name != 'nt' or not path or not PureWindowsPath(path).is_absolute() or not os.path.isfile(path):
        return None
    from ctypes import wintypes
    user, gdi = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
    user.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(wintypes.HANDLE),
                                          ctypes.POINTER(wintypes.UINT), wintypes.UINT, wintypes.UINT]
    user.DestroyIcon.argtypes = [wintypes.HANDLE]
    user.GetDC.restype, user.GetDC.argtypes = wintypes.HANDLE, [wintypes.HANDLE]
    user.ReleaseDC.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    user.DrawIconEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_int, wintypes.HANDLE, ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.HANDLE,
                                wintypes.UINT]
    gdi.CreateCompatibleDC.restype, gdi.CreateCompatibleDC.argtypes = wintypes.HANDLE, [wintypes.HANDLE]
    gdi.CreateDIBSection.restype = wintypes.HANDLE
    gdi.CreateDIBSection.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    gdi.SelectObject.restype, gdi.SelectObject.argtypes = wintypes.HANDLE, [wintypes.HANDLE, wintypes.HANDLE]
    gdi.DeleteObject.argtypes = gdi.DeleteDC.argtypes = [wintypes.HANDLE]
    handle, number = wintypes.HANDLE(), wintypes.UINT()
    if user.PrivateExtractIconsW(str(path), index, ICON_SIDE, ICON_SIDE, ctypes.byref(handle), ctypes.byref(number), 1, 0) != 1 or not handle.value:
        return None
    screen = user.GetDC(None)
    memory = gdi.CreateCompatibleDC(screen)
    header = _BitmapHeader(ctypes.sizeof(_BitmapHeader), ICON_SIDE, -ICON_SIDE, 1, 32)

    def drawn(how):
        """The icon's colours (DI_NORMAL, 3) or its mask (DI_MASK, 1) on a black square."""
        bits = ctypes.c_void_p()
        bitmap = gdi.CreateDIBSection(memory, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not bitmap or not bits.value:
            return None
        before = gdi.SelectObject(memory, bitmap)
        try:
            user.DrawIconEx(memory, 0, 0, handle, ICON_SIDE, ICON_SIDE, 0, None, how)
            gdi.GdiFlush()
            return ctypes.string_at(bits.value, ICON_SIDE * ICON_SIDE * 4)
        finally:
            gdi.SelectObject(memory, before)
            gdi.DeleteObject(bitmap)
    try:
        colours = drawn(3)
        mask = drawn(1) if colours is not None and not any(colours[3::4]) else None
    finally:
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, screen)
        user.DestroyIcon(handle)
    if colours is None:
        return None
    from PIL import Image, ImageOps
    size = (ICON_SIDE, ICON_SIDE)
    if mask is None:                    # drawn on black: its colours are already multiplied by its transparency
        image = Image.frombuffer('RGBa', size, colours, 'raw', 'BGRa', 0, 1).convert('RGBA')
    else:                               # an old icon without transparency of its own: its mask, white where nothing is drawn
        image = Image.frombuffer('RGB', size, colours, 'raw', 'BGRX', 0, 1).convert('RGBA')
        image.putalpha(ImageOps.invert(Image.frombuffer('RGB', size, mask, 'raw', 'BGRX', 0, 1).convert('L')))
    return _png(image)


# --- Linux -----------------------------------------------------------------------------------------------------------

def _linux(path) -> Choice:
    if path.suffix.lower() == '.desktop':
        return read_desktop(path)
    # what the kernel can run: a program (an AppImage is one), a script, a Windows program where Wine takes them. A disk or a share of
    # another system says that every file may be run.
    with path.open('rb') as file:
        if not file.read(4).startswith((b'\x7fELF', b'#!', b'MZ')):
            raise Refused('other_not_program')
    if not os.access(path, os.X_OK):
        raise Refused('other_no_right')
    return Choice(path.stem if path.suffix.lower() in ('.appimage', '.sh', '.x86_64', '.x86') else path.name, FILE, str(path))


def read_desktop(path) -> Choice:
    fields = _ini(path, 'Desktop Entry')
    if fields.get('type', 'Application') != 'Application' or fields.get('terminal', '').strip().lower() == 'true':
        raise Refused('other_not_program')
    try:
        words = shlex.split(fields.get('exec', '').replace('\\\\', '\\'))
    except ValueError:
        raise Refused('other_not_program') from None
    # the codes a file manager fills in with files, an icon or a title: a program started from here has none
    words = [word.replace('%%', '%') for word in words if not re.fullmatch(r'%[a-zA-Z]', word)]
    program = shutil.which(words[0]) if words else None
    if program is None or not file_allowed(program, 'linux'):
        raise Refused('other_not_program')
    folder = fields.get('path', '').strip()
    name = fields.get('name', '').strip() or path.stem
    return Choice(name[:200], FILE, program, shlex.join(words[1:]), folder if folder.startswith('/') else '', desktop_icon(fields.get('icon', '').strip()))


def desktop_icon(name, roots=None) -> bytes | None:
    """The PNG of a `.desktop`'s Icon: its full path, or a name of the system's icons, the largest first."""
    if not name:
        return None
    if roots is None:
        shares = os.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share'
        roots = [Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share'), Path.home() / '.local/share/flatpak/exports/share',
                 Path('/var/lib/flatpak/exports/share'), *map(Path, filter(None, shares.split(':')))]
    if name.startswith('/'):
        places = [Path(name)]
    elif re.fullmatch(r'[\w.+-]{1,200}', name):
        file = name if name.lower().endswith('.png') else name + '.png'
        places = [root / 'icons/hicolor' / f'{side}x{side}' / 'apps' / file for side in (256, 512, 192, 128, 96, 64, 48) for root in roots]
        places += [root / 'pixmaps' / file for root in roots]
    else:
        return None
    for place in places:
        try:
            if place.is_file() and place.stat().st_size <= MOST_BYTES:
                return image_png(place.read_bytes(), ICON_SIDE)
        except OSError:
            pass
    return None


# --- pictures --------------------------------------------------------------------------------------------------------

def _png(image) -> bytes:
    out = BytesIO()
    image.save(out, format='PNG')
    return out.getvalue()


def image_png(payload, side) -> bytes | None:
    """An image's bytes as a PNG of at most `side` px; None when it is not one, or beyond what the box art's reader takes."""
    from PIL import Image
    try:
        with Image.open(BytesIO(payload), formats=PICTURES) as source:
            if source.width * source.height > MOST_PIXELS:
                return None
            image = source.convert('RGBA')
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    image.thumbnail((side, side), Image.Resampling.LANCZOS)
    return _png(image)
