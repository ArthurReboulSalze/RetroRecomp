"""Process-local, OFL font subsets; no installation or system font changes."""
from __future__ import annotations
import ctypes
import ctypes.util
import os
from pathlib import Path
from .paths import ASSETS

_loaded = False
# The log's and the logo's fixed-width face: Share Tech Mono (SIL OFL 1.1) cut down, licenses/ShareTechMono.md. A minimal Linux has no monospace font at all.
MONO_FILE = 'RetroRecomp-Mono.ttf'
MONO_FAMILY = 'RetroRecomp Mono'


def load_fonts():
    global _loaded
    if _loaded:
        return
    paths = [ASSETS/'assets'/f'RetroRecomp-UI-{face}.otf' for face in ('JP','SC')]
    paths.append(ASSETS/'assets'/MONO_FILE)
    if not all(path.is_file() for path in paths):
        raise RuntimeError('Retro-Recomp interface font subsets are missing.')
    if os.name == 'nt':
        add = ctypes.WinDLL('gdi32', use_last_error=True).AddFontResourceExW
        add.argtypes = (ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_void_p)
        add.restype = ctypes.c_int
        for path in paths:
            if not add(str(path),0x10,None):
                raise OSError('Unable to load the Retro-Recomp interface font.')
    else:
        library = ctypes.util.find_library('fontconfig')
        if not library:
            raise OSError('Fontconfig is required for the multilingual interface. Install the fontconfig package '
                          '(sudo dnf install fontconfig, or sudo apt install fontconfig).')
        fc = ctypes.CDLL(library)
        fc.FcConfigGetCurrent.restype = ctypes.c_void_p
        fc.FcConfigAppFontAddFile.argtypes = (ctypes.c_void_p,ctypes.c_char_p)
        fc.FcConfigAppFontAddFile.restype = ctypes.c_int
        config = fc.FcConfigGetCurrent()
        for path in paths:
            if not fc.FcConfigAppFontAddFile(config,os.fsencode(path)):
                raise OSError('Unable to load the Retro-Recomp interface font.')
    _loaded = True


def font_file(language):
    """The file of the interface's face for `language`, for a word drawn into a picture (the Convert button): Segoe UI on
    Windows as `family` gives it, else the bundled subsets (JP for every other script, SC for Chinese); None when absent."""
    if os.name == 'nt' and language not in ('zh', 'ja'):
        path = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts' / 'segoeui.ttf'
    else:
        path = ASSETS / 'assets' / f"RetroRecomp-UI-{'SC' if language == 'zh' else 'JP'}.otf"
    return path if path.is_file() else None


def family(language):
    # Keep the original Windows UI face for Latin and Cyrillic. The CJK subset
    # is needed for Chinese/Japanese, not for every translated interface.
    if os.name == 'nt' and language not in ('zh', 'ja'):
        return 'Segoe UI'
    return 'RetroRecomp UI SC' if language == 'zh' else 'RetroRecomp UI JP'


def ui_scale(master):
    """The screen's Tk scaling relative to 96 dpi, clamped to 1.0..3.0: 1.0 on Windows today (the converter is DPI unaware, Tk is told 96
    dpi at every Windows scale), the real factor on Linux (1.5 at 144 dpi). The ONE definition of it: the hero pictures (gui_icons) and the
    rounded skin (rounded_skin) size their pictures with it, once at start."""
    try:
        factor = float(master.tk.call('tk', 'scaling')) / (96 / 72)
    except Exception:
        return 1.0
    return min(3.0, max(1.0, factor))


TOOLBAR_SCALE_MAX = 1.25


def toolbar_scale(master):
    """The scale of the converter's toolbar pictures (the hero buttons, the view switch, Front-end and Multiplayer): the
    screen's (ui_scale) up to 125 % (Arthur, 20 Nov 2026: on a Linux HiDPI screen the toolbar follows the screen's scaling but
    stops at 125 %). 1.0 on Windows today."""
    return min(ui_scale(master), TOOLBAR_SCALE_MAX)


def scaled(master, pixels):
    """A window size written for 96 dpi, in the pixels of this screen: `pixels` times `ui_scale(master)`, so 1120 stays 1120 on Windows and
    becomes 1680 at 144 dpi on Linux, where the fonts and the skin already follow Tk scaling. For window sizes only: a size measured with
    winfo_reqwidth() is already in screen pixels. Callers keep their own screen clamp."""
    return round(pixels * ui_scale(master))
