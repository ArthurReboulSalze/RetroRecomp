"""What the firmware options hold, in a line or one per zone, for the Options page (interface code, MIT).

A machine that picks a BIOS per game (PlayStation, Mega-CD, Saturn) says it zone by zone: the image its games would get from the file or folder
set, or that the zone has none. A machine that uses one image for every game names that image. The words come from the machine's own
choice (`choose`, `candidates`, `find`), never from a second rule here, so the line and the conversion agree.

Nothing is written, and nothing is refused here: a conversion makes its own checks. A field whose content only the converter's later
steps can judge (an X68000 ROM, C-BIOS) gets no line rather than a doubtful one.
"""
from __future__ import annotations

from pathlib import Path

from .paths import selected_bios_path


def _zones(tr, zones) -> str:
    return '\n'.join(tr('firmware_zone', zone=tr('firmware_zone_' + zone), held=text) for zone, text in zones)


def _megacd(path, tr) -> str:
    from . import megacd_bios
    zones = []
    for zone in ('jp', 'us', 'eu'):
        bios = megacd_bios.choose(path, zone) if path else None
        if bios is None:
            text = tr('firmware_zone_missing')
        elif megacd_bios.refused(bios):
            text = tr('firmware_zone_too_old', version=bios.known.version)
        else:
            text = bios.known.version
        zones.append((zone, text))
    return _zones(tr, zones)


def _psx(path, tr) -> str:
    from . import psx_bios
    zones = []
    for zone, region in (('jp', 'ntsc-j'), ('us', 'ntsc-u'), ('eu', 'pal')):
        bios = psx_bios.choose([path], region) if path else None
        zones.append((zone, f'{bios.model} {bios.version}' if bios else 'OpenBIOS'))
    return _zones(tr, zones)


def _one(tr, name) -> str:
    return tr('firmware_held', name=name) if name else tr('firmware_held_none')


def _gba(path, tr) -> str:
    from . import gba_bios
    status = gba_bios.status(path)
    if status in (gba_bios.MISSING, gba_bios.UNKNOWN):
        return _one(tr, '')
    return _one(tr, path.name if status == gba_bios.ORIGINAL else f'{path.name} (emibios)')


def _tos(path, tr) -> str:
    from .atarist_tos import candidates
    found = candidates(path)
    return _one(tr, found[0].label() if found else '')


def _pcecd(path, tr) -> str:
    from .pcecd_card import choose
    card = choose([path])
    return _one(tr, f'{card.name} {card.version} ({card.region.upper()})' if card else '')


def _cdi(path, tr) -> str:
    from .cdi_rom import choose
    rom = choose([path])
    return _one(tr, rom.known.model if rom else '')


def _cdi_cartridge(path, tr) -> str:
    from .cdi_rom import cartridge
    return _one(tr, 'Digital Video (VMPEG)' if cartridge(path) else '')


def _saturn(path, tr) -> str:
    """The two zones whose discs are converted (saturn_bios.ZONES)."""
    from .saturn_bios import SUPPORTED, SaturnBiosError, find
    zones = []
    for zone, area in (('jp', 'J'), ('us', 'U')):
        try:
            text = SUPPORTED[find(path, area)[2]] if path else tr('firmware_zone_missing')
        except SaturnBiosError:
            text = tr('firmware_zone_missing')
        zones.append((zone, text.removesuffix(')').rpartition('BIOS ')[2]))
    return _zones(tr, zones)


def _amiga_cd(system: str):
    def held_there(path, tr) -> str:
        from .amiga_cd32_rom import NAMES, RomsMissing, chosen
        machine, names = NAMES[system]
        try:
            chosen(path, system)
        except RomsMissing as error:                # one of the two: the line names it; the conversion says the other
            return _one(tr, ', '.join(name.removeprefix('the ') for role, name in names.items() if role not in error.missing))
        return _one(tr, machine + ': ' + ', '.join(name.removeprefix('the ') for name in names.values()))
    return held_there


ZONED = {'megacd_bios': _megacd, 'psx_bios': _psx, 'saturn_bios': _saturn}       # said even when nothing is set
SINGLE = {'gba_bios': _gba, 'atarist_tos': _tos, 'pcecd_system_card': _pcecd, 'cdi_player_rom': _cdi, 'cdi_cartridge_rom': _cdi_cartridge,
          'cd32_roms': _amiga_cd('cd32'), 'cdtv_roms': _amiga_cd('cdtv')}


def _by_content(option: str, path: Path, tr) -> str:
    """The other options: the name the folder search gives the file, or nothing when its check does not know it."""
    from .firmware_search import MAX_FILE_BYTES, RECOGNISERS
    recogniser = RECOGNISERS.get(option)
    if recogniser is None or recogniser.near is not None or not path.is_file():
        return ''
    size = path.stat().st_size
    if size > MAX_FILE_BYTES or not recogniser.check.accepts(size, path.suffix.casefold()):
        return ''
    roles = [hit[1] for hit in recogniser.check.identify(path) if hit[0] == option]
    return _one(tr, roles[0]) if roles else ''


def held(option: str, value, tr) -> str:
    """The line under the field of `option` set to `value`; '' when there is nothing sure to say. Never raises: a share that is gone or
    a broken file is said as a path that cannot be read."""
    path = selected_bios_path(value)
    try:
        if path is not None and not path.exists():
            return tr('firmware_held_gone')
        if option in ZONED:
            return ZONED[option](path, tr)
        if path is None:
            return ''
        return SINGLE[option](path, tr) if option in SINGLE else _by_content(option, path, tr)
    except OSError:
        return tr('firmware_held_gone')
    except Exception:            # a damaged or foreign file, whatever its reader raised
        return tr('firmware_held_none') if option in ZONED or option in SINGLE else ''
