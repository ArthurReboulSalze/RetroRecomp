"""What the options of both windows (the Tk one, gui_options.py, and the Rust one through ui_bridge_options.py) read without
an interface: how each machine's page differs from the plain one, the firmware rows and their checks, and the time one game
takes at a scan level. No Tk here."""
from __future__ import annotations

import importlib

from .paths import selected_bios_path

# How each machine's options page differs from the plain one. The page itself is built from the profile; a machine missing
# from the table gets the plain look: no extra checkbox. 'note' is the interface key of the machine's note (the « i » beside
# the list of machines) when it is not 'options_<id>_note'. The Sega mapper checkbox (« extended ») is gone since 1.15.2: the
# Master System's and the Game Gear's two engines are the page's « Core » choice (machine_cores.py), and the saved `backend`
# value is read once as that choice.
PAGE_LAYOUT = {
    'gbc': {'note': 'options_gb_note'},      # the Game Boy's deep validation, same words
    'sms': {'note': 'options_sega_note'},
    'gg': {'note': 'options_sega_note'},
}


def page_note(system: str) -> str:
    """The interface key of a machine's note."""
    return PAGE_LAYOUT.get(system, {}).get('note', 'options_' + system + '_note')


# A firmware row (OptionKey kind 'path'): the space above its label, the file types of Browse, the title of the
# dialog ('browse', or the option's own label), whether the saved path is shown resolved against the export
# folder ('resolve'; the X68000's two files are still shown as saved, as in 1.6.2) and, for a firmware the
# window can verify, the (module, function) that does it: the row then has a Check button and a status line.
# 'folder' adds a second Browse button for a folder (the Amiga Kickstart row takes a file or a folder); 'text' says that the
# check function returns the status text itself (it is given the interface language) instead of an identity to report.
FIRMWARE_ROWS_DEFAULT = {'pady': (8, 4), 'title': 'browse', 'resolve': False,
                         'filetypes': [('ROM / DAT', '*.dat *.rom *.bin'), ('All files', '*.*')]}
FIRMWARE_ROWS = {
    'ng_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('ZIP', '*.zip')], 'resolve': True,
                'check': ('neogeo_home', 'bios_status')},
    'qsound_rom': {'pady': (8, 8), 'title': 'label', 'filetypes': [('ZIP / BIN', '*.zip *.bin'), ('All files', '*.*')], 'resolve': True,
                   'check': ('cps1_qsound', 'validate_dsp_rom')},
    'amiga_kickstart': {'pady': (0, 8), 'title': 'label', 'filetypes': [('Kickstart', '*.rom *.bin'), ('All files', '*.*')],
                        'resolve': True, 'folder': True, 'text': True, 'check': ('amiga_kickstart', 'validate_kickstarts')},
    'a1200_kickstart': {'pady': (0, 8), 'title': 'label', 'filetypes': [('Kickstart', '*.rom *.bin'), ('All files', '*.*')],
                        'resolve': True, 'folder': True, 'text': True, 'check': ('amiga_kickstart', 'validate_kickstarts')},
    # The CD-i's Digital Video cartridge: optional, one file (read by content, no Check button).
    'cdi_cartridge_rom': {'pady': (0, 8), 'title': 'label', 'filetypes': [('ZIP / ROM', '*.zip *.rom *.bin'), ('All files', '*.*')],
                          'resolve': True},
    # A BIOS per zone: a folder holding one of each zone serves every disc, so the row offers the folder too.
    'psx_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('BIOS', '*.bin *.rom'), ('All files', '*.*')],
                 'resolve': True, 'folder': True},
    'megacd_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('BIOS', '*.bin *.rom'), ('All files', '*.*')],
                    'resolve': True, 'folder': True},
    'saturn_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('BIOS', '*.bin *.rom'), ('All files', '*.*')],
                    'resolve': True, 'folder': True},
    # The two ROMs of the Amiga CD32, and of the CDTV: the folder that holds them, or one file with both. The line under the field says what it holds.
    'cd32_roms': {'pady': (0, 8), 'title': 'label', 'filetypes': [('ROM', '*.rom *.bin'), ('All files', '*.*')],
                  'resolve': True, 'folder': True},
    'cdtv_roms': {'pady': (0, 8), 'title': 'label', 'filetypes': [('ROM', '*.rom *.bin'), ('All files', '*.*')],
                  'resolve': True, 'folder': True},
    # The Atari ST TOS: a file or a folder like the Kickstart, but without a Check button (the conversion reads it by content).
    'atarist_tos': {'pady': (0, 8), 'title': 'label', 'filetypes': [('TOS', '*.img *.rom'), ('All files', '*.*')],
                    'resolve': True, 'folder': True},
    # The MSX BIOS: one file (a 32 KiB main ROM), optional; without it the machine boots C-BIOS. No Check button (read by content).
    'msx_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('MSX BIOS', '*.rom *.bin'), ('All files', '*.*')],
                 'resolve': True},
    # The MSX2 BIOS pair: the main ROM and its 16 KiB sub-ROM, both optional; without them the machine boots C-BIOS's MSX2 images.
    'msx2_bios': {'pady': (0, 8), 'title': 'label', 'filetypes': [('MSX2 BIOS', '*.rom *.bin'), ('All files', '*.*')],
                  'resolve': True},
    'msx2_subrom': {'pady': (0, 8), 'title': 'label', 'filetypes': [('MSX2 sub-ROM', '*.rom *.bin'), ('All files', '*.*')],
                    'resolve': True},
}


def firmware_row(name: str) -> dict:
    """The row of the firmware option `name`, defaults filled in."""
    return {**FIRMWARE_ROWS_DEFAULT, **FIRMWARE_ROWS.get(name, {})}


def firmware_status(tr, language, name, value):
    """(ok, status text) of the firmware option `name` set to `value`: the « Find firmware » dialog runs it on a worker thread
    (a folder of Kickstarts on a network share is read for about a second). A file that cannot be read (a share gone, a broken
    archive) is said invalid, never raised."""
    module, function = FIRMWARE_ROWS[name]['check']
    validate = getattr(importlib.import_module('.' + module, __package__), function)
    path = selected_bios_path(value)
    if path is None:
        return False, tr(name + '_missing')
    try:
        if FIRMWARE_ROWS[name].get('text'):
            return True, validate(path, language)
        info = validate(path)
        return True, tr(name + ('_dual' if 'aes' in info else '_valid'))
    except (ValueError, OSError) as exc:
        return False, tr(name + '_invalid', error=str(exc))
    except Exception as exc:                      # anything else a broken file raises (zipfile.BadZipFile, ...)
        return False, tr(name + '_invalid', error=type(exc).__name__)


def level_estimate_text(console: str, level: str, tr) -> str:
    """The time one game of `console` usually takes at scan `level` on the reference PC, and what other players' paths
    change: the « i » after the scan level of a machine's page. Empty when nothing was measured."""
    from . import time_estimates
    found = time_estimates.game_time(console, level)
    if found is None:
        return ''
    span = lambda low, high: time_estimates.span_text(low, high, tr)
    text = tr('estimate_level' if found.measured else 'estimate_level_derived',
              span=span(found.low, found.high), reference=time_estimates.reference_label())
    effect = time_estimates.paths_effect(console)
    if not effect:
        return text
    text += ' ' + tr('estimate_paths_' + effect)
    received = time_estimates.with_paths_time(console)
    return text + (' ' + tr('estimate_paths_time', span=span(*received)) if received else '')
