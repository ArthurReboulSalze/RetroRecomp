"""Find the firmware the machines need in a folder the player chooses (interface code, MIT).

The Options window's « Find firmware in a folder… » walks one folder and its subfolders once and proposes, option by option,
the files that fill the machines' firmware paths (the profiles' `OptionKey(kind='path')`). It is meant for a frontend's BIOS
folder (Batocera's `bios`) or any pile of loose BIOS files.

* A file is recognised by its content, never by its name: each option names, in `RECOGNISERS`, the check the converter already
  makes (the Neo Geo archive's members, the QSound DSP's CRC and SHA-1, the Game Boy Advance BIOS's SHA-1, the PlayStation table,
  the Kickstart and TOS headers, the MSX ROM signatures, the ZX Spectrum ROMs' SHA-256, the CPC firmware's
  SHA-1). Where the converter only checks a size (the X68000), `KNOWN_DIGESTS`
  holds the public digests of the images (data, one table). A renamed file is found; an unknown or damaged one is left out.
* An MSX BIOS is several files of one machine (main ROM, sub-ROM, disk ROM, MSX-MUSIC), and a frontend's folder holds many
  machines' side by side: `MSX_SETS` says by digest which belong together, so the search proposes one machine's set. A field that
  holds C-BIOS, which the converter uses by itself when the field is empty, is proposed for replacement like an empty one.
* The registry is keyed by option name and every path option of every profile must appear in it
  (`tests/test_machine_registry.py`); a new machine adds its line here, and the search itself holds no list of machines.
* The walk is bounded: files over `MAX_FILE_BYTES` are not read, links, junctions and other reparse points are never
  followed, at most `MAX_FILES` files are looked at, and a cancel event stops it. The only folders read outside the chosen one are
  the BIOS folders a front-end keeps next to its `roms` folder (`sibling_bios_folders`: Batocera's `bios`, RetroArch's `system`),
  which are walked first so that the file limit never stops the walk before them.
* Nothing is written, copied, moved or uploaded here: `search` reads, `review` proposes, `to_apply` returns the paths the
  player ticked, which the window writes to its fields as the Browse buttons do. A path is kept as it is on disk.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import stat
import struct
from typing import Callable
import zipfile
import zlib

from .game_logs import swallowed

# What a reader raises on a damaged or foreign file: an ordinary answer (the file is left out), never a line in bridge.log.
DAMAGED_FILE = (ValueError, EOFError, struct.error, zlib.error, zipfile.BadZipFile)

FORMAT = 1
MAX_FILE_BYTES = 16 * 1024 * 1024     # the largest firmware file a machine reads is a few MiB (an MVS BIOS archive)
MAX_FILES = 100_000                   # files looked at before the walk stops (the window says so)
PROGRESS_EVERY = 200

# Digests of firmware whose converter check is a size only (data, keyed by SHA-1, the identifier the public lists use).
# Source: MAME 0.289, `mame -listxml x68000 x68kxvi` (iplrom.dat, iplromxv.dat, iplromco.dat, cgrom.dat), read on
# 15 Nov 2026 as facts. Rank: the plain X68000's IPL first (the machine the converter models, the file px68k loads); the
# X68030's IPL 1.3 (iplrom30.dat) is left out, as the converter models a 68000 machine.
KNOWN_DIGESTS = {
    '0ed038ed2133b9f78c6e37256807424e0d927560': ('x68_ipl', 'IPL 1.0 (X68000)', 0),
    'e33cdcdb69cd257b0b211ef46e7a8b144637db57': ('x68_ipl', 'IPL 1.1 (X68000 XVI)', 1),
    '77511fc58798404701f66b6bbc9cbde06596eba7': ('x68_ipl', 'IPL 1.2 (X68000 Compact)', 2),
    '8d72c5b4d63bb14c5dbdac495244d659aa1498b6': ('x68_cgrom', 'CGROM (X68000)', 0),
}

# The MSX machine sets (data, by SHA-1): which sub-ROM, disk ROMs and MSX-MUSIC ROM belong to a main ROM, in the order of
# preference. Source: MAME 0.289, `mame -listxml` of the MSX drivers, read on 29 Nov 2026 as facts (the disk controllers
# checked against openMSX's machine descriptions). The set with the most of its files in the folder wins, the order settling a tie.
# Japanese machines come first: most of the library is Japanese, and an MSX2's BIOS sets the game's 50 or 60 Hz. The converter's
# disk interface is the TC8566AF's (the Panasonic and Sanyo MSX2+).
MSX_SETS = {     # main ROM option: (machine, main, sub-ROM, disk ROMs, MSX-MUSIC ROM)
    'msx_bios': (
        ('Japanese MSX', '302afb5d8be26c758309ca3df611ae69cced2821', None, (), None),
        ('European MSX, Philips VG-8020', 'e998f0c441f4f1800ef44e42cd1659150206cf79', None, (), None),
    ),
    'msx2_bios': (
        ('Japanese MSX2, Sony HB-F1II', '0081ea0d25bc5cd8d70b60ad8cfdc7307812c0fd',
         '0fbd45ef3dd7bb82d4c31f1947884f411f1ca344', (), None),
        ('Japanese MSX2, Sony HB-F1', '0081ea0d25bc5cd8d70b60ad8cfdc7307812c0fd',
         'b8e30d604d319d511cbfbc61e5d8c38fbb9c5a33', (), None),
        ('European MSX2, Philips NMS 8250', '6103b39f1e38d1aa2d84b1c3219c44f1abb5436e',
         '5c1f9c7fb655e43d38e5dd1fcc6b942b2ff68b02', (), None),
    ),
    'msx2plus_bios': (
        ('Panasonic FS-A1WSX', 'f4433752d3bf876bfefb363c749d4d2e08a218b6', 'fe0254cbfc11405b79e7c86c7769bd6322b04995',
         ('7ed7c55e0359737ac5e68d38cb6903f9e5d7c2b6',), 'aad42ba4289b33d8eed225d42cea930b7fc5c228'),
        ('Panasonic FS-A1WX', 'e90f80a61d94c617850c415e12ad70ac41e66bb7', 'fe0254cbfc11405b79e7c86c7769bd6322b04995',
         ('bb59c849898d46a23fdbd0cc04ab35088e74a18d', '2a0d228afde36ac7c5d3c2aac9c7c664dd071a8c'),
         '6354ccc5c100b1c558c9395fa8c00784d2e9b0a3'),
        ('Sanyo PHC-70FD2', 'e90f80a61d94c617850c415e12ad70ac41e66bb7', 'fe0254cbfc11405b79e7c86c7769bd6322b04995',
         ('9efa744be8355675e7bfdd3976bbbfaf85d62e1d',), 'aad42ba4289b33d8eed225d42cea930b7fc5c228'),
    ),
}
# Disk ROMs of another controller (WD2793: Philips NMS 8250, National FS-4700F), which the converter's disk interface cannot run.
MSX_OTHER_DISKS = frozenset({'c3efedda7ab947a06d9345f7b8261076fa7ceeef', '78cd7f847e77fd8cd51a647efb2725ba93f4c471'})
# Each other file of a set and the main ROM option of its machine.
MSX_COMPANIONS = {'msx2_subrom': 'msx2_bios', 'msx2plus_subrom': 'msx2plus_bios', 'msx2plus_diskrom': 'msx2plus_bios',
                  'msx2plus_fmbios': 'msx2plus_bios'}


@dataclass(frozen=True)
class Hit:
    """One candidate for one option: the path the option would hold (a file, or the folder of a machine that reads a
    folder), a language-free description, the converter's preference (smaller first) and the identity of the content
    (equal digests: the same firmware, so two copies are not a choice to make)."""
    option: str
    path: Path
    role: str
    rank: tuple = ()
    digest: str = ''
    ident: str = ''          # its SHA-1, where a table of sets reads it (the MSX ROMs)
    known: bool = False      # a file of a known machine set, not only one that passes a check
    slot: str = ''           # the games it serves (a zone, a Kickstart version), where the machine picks an image per game
    files: tuple = ()        # the images of a folder to make from several (`_gathered`): `path` is then that folder
    roles: tuple = ()        # each image of a folder (`_by_folder`), for an option that needs several of them together (`lacks`)


@dataclass(frozen=True)
class Check:
    """One way of recognising files: the sizes (and suffix) it reads, and the hits it finds in one file."""
    accepts: Callable[[int, str], bool]
    identify: Callable[[Path], list]


@dataclass(frozen=True)
class Recogniser:
    """How one firmware option is found. `target` 'folder': the machine reads a folder (it picks the image a game needs),
    so the option is given the folder that holds the images. `near`: a check that cannot tell this firmware from other
    files of its size; only files in a folder that holds a recognised `near` firmware are proposed, and never a file
    another option recognised; and only from the folder of the preferred `near` firmware (the home of that machine's
    files), or, when the home holds none, from the other folders holding a `near` firmware. `beside`: a firmware with a real check, preferred in that home folder. `pair`: a sub-ROM checked together with
    the preferred main ROM of (option, generation)."""
    check: Check
    source: str
    target: str = 'file'
    near: str | None = None
    beside: str | None = None
    pair: tuple | None = None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- the checks: each calls the converter's own validation ---------------------------------------------------------------

def _neogeo(path: Path) -> list:
    from .neogeo import validate_bios
    info = validate_bios(path)
    if info.get('family'):
        return []         # NeoFree BIOS: the converter has its own copy, and it is not the player's BIOS
    aes = 'aes' in info
    digest = info['sha256'] + (f":{info['aes'].get('crc32')}" if aes else '')
    return [('ng_bios', 'MVS BIOS (Europe)' + (' + AES' if aes else ''), (0 if aes else 1,), digest)]


def _qsound(path: Path) -> list:
    from .cps1_qsound import validate_dsp_rom
    info = validate_dsp_rom(path)
    return [('qsound_rom', 'DL-1425 (QSound DSP)', (0,), info['sha256'])]


def _gba(path: Path) -> list:
    from . import gba_bios
    # emibios as it comes with us is nobody's own file; one the player changed is
    names = {gba_bios.ORIGINAL: ('Game Boy Advance BIOS', 0), gba_bios.CHANGED: ('emibios (changed)', 1)}
    name, rank = names.get(gba_bios.status(path), ('', 0))
    return [('gba_bios', name, (rank,), _sha256(path))] if name else []


def _psx(path: Path) -> list:
    from . import psx_bios
    bios = psx_bios.identify(path)
    if bios.free:
        return []         # OpenBIOS: the converter embeds its own copy
    preferred = psx_bios.PREFERRED.get(bios.region)
    return [('psx_bios', f'{bios.model} {bios.version} ({(bios.region or "").upper()})',
             (0 if bios.model == preferred else 1,), bios.sha256, '', False, bios.region)]


def _pcecd(path: Path) -> list:
    from . import pcecd_card
    card = pcecd_card.identify(path)
    return [('pcecd_system_card', f'{card.name} {card.version} ({card.region.upper()})', (0 if card.checked == 'engine' else 1,), card.sha256)]


def _cdi(path: Path) -> list:
    from . import cdi_rom
    best = cdi_rom.scan(path)[0]
    return [('cdi_player_rom', best.known.model, (cdi_rom.KNOWN.index(best.known),), best.sha256)]


def _cdi_cartridge(path: Path) -> list:
    from . import cdi_rom
    image = cdi_rom.cartridge_in(path)
    return [] if image is None else [('cdi_cartridge_rom', 'Digital Video cartridge (VMPEG)', (0,), hashlib.sha256(image).hexdigest())]


def _kickstart(path: Path) -> list:
    from .amiga_kickstart import scan
    found = []
    for record in scan(path).records:
        version = record.version or {}
        a500 = 0 if version.get('version') == '34.005' else 1 if version else 2
        a1200 = 0 if version.get('version') == '40.068' and version.get('model') == 'A1200' else 1 if version else 2
        slot = f"{version['version']} {version['model']}" if version else ''
        found += [('amiga_kickstart', 'Kickstart ' + record.label(), (a500,), record.sha256, '', False, slot),
                  ('a1200_kickstart', 'Kickstart ' + record.label(), (a1200,), record.sha256, '', False, slot)]
    return found


def _tos(path: Path) -> list:
    from .atarist_tos import identify
    image = identify(path)
    return [('atarist_tos', image.label(), (-image.version,), image.sha256)] if image else []


def _x68000(path: Path) -> list:
    data = path.read_bytes()
    known = KNOWN_DIGESTS.get(hashlib.sha1(data).hexdigest())
    return [(known[0], known[1], (known[2],), hashlib.sha256(data).hexdigest())] if known else []


def _cpc(path: Path) -> list:
    from .cpc_firmware import identify
    found = identify(path)
    return [(found.option, found.label, (found.rank,), found.sha256)] if found else []


def _c64(path: Path) -> list:
    from .c64_firmware import identify_all
    return [(f.option, f.label, (f.rank,), f.sha256) for f in identify_all(path)]


def _msx_main(path: Path) -> list:
    from .msx_cbios import is_cbios
    from .msx_conversion import _main_rom
    data = path.read_bytes()
    if is_cbios(data):       # C-BIOS is never proposed as the player's own BIOS
        return []
    digest, ident = hashlib.sha256(data).hexdigest(), hashlib.sha1(data).hexdigest()
    for generation, option, role in ((0, 'msx_bios', 'MSX BIOS'), (1, 'msx2_bios', 'MSX2 BIOS'),
                                     (2, 'msx2plus_bios', 'MSX2+ BIOS')):
        try:
            _main_rom(path, generation)
        except ValueError:
            continue
        return [(option, role, (0,), digest, ident)]
    return []


def _disk_interface(data: bytes) -> bool:
    """An MSX disk ROM's driver entries: jumps at 4010h, 4013h, 4016h, 4019h and 401Ch (DSKIO to DSKFMT). Another "AB" ROM of
    16 KiB (a BASIC compiler, a kanji driver) has none."""
    return all(data[at] == 0xC3 for at in (0x10, 0x13, 0x16, 0x19, 0x1C))


def _msx_16k(path: Path) -> list:
    """A 16 KiB MSX ROM: the MSX-MUSIC BIOS (signature), else a disk ROM (header and driver entries: still a weak check), else a
    sub-ROM candidate (verified with its main ROM once the walk is over)."""
    from .msx_cbios import is_cbios
    from .msx_conversion import own_diskrom, own_fmbios
    data = path.read_bytes()
    if is_cbios(data):
        return []
    digest, ident = hashlib.sha256(data).hexdigest(), hashlib.sha1(data).hexdigest()
    if ident in MSX_OTHER_DISKS:
        return []
    for option, role, check in (('msx2plus_fmbios', 'MSX-MUSIC BIOS', own_fmbios), ('msx2plus_diskrom', 'MSX disk ROM', own_diskrom)):
        try:
            check(path)
        except (ValueError, RuntimeError):
            continue
        if option == 'msx2plus_diskrom' and not _disk_interface(data):
            continue
        return [(option, role, (0,), digest, ident)]
    if data[:2] != b'CD':
        return []
    return [('msx2_subrom', 'MSX2 sub-ROM', (0,), digest, ident), ('msx2plus_subrom', 'MSX2+ sub-ROM', (0,), digest, ident)]


def _msx_kanji(path: Path) -> list:
    from .msx_conversion import own_kanji
    own_kanji(path)
    return [('msx2plus_kanji', 'MSX kanji ROM', (0,), _sha256(path))]


def _zxs(path: Path) -> list:
    """A ZX Spectrum ROM, by the SHA-256 the converter accepts (zxs_roms.own_rom): the 48K ROM, the 128K pair as one image,
    or the 128K editor ROM when its BASIC ROM lies beside it. The ROM the converter fetches itself is the same image."""
    from .zxs_roms import known_digest, own_rom
    data = path.read_bytes()
    name = known_digest(data)
    if name == '48.rom':
        return [('zxs_rom48', 'ZX Spectrum 48K ROM', (0,), hashlib.sha256(data).hexdigest())]
    if name in ('128', '128-0.rom'):
        try:
            rom = own_rom(path, '128k')
        except (OSError, ValueError):
            return []
        return [('zxs_rom128', 'ZX Spectrum 128K ROM', (0 if name == '128' else 1,), rom.sha256)]
    return []


def _coleco(path: Path) -> list:
    """The ColecoVision BIOS, by the SHA-256 the converter accepts (coleco_bios.own_bios)."""
    from .coleco_bios import identify
    found = identify(path)
    return [('coleco_bios', found[0], (0,), found[1])] if found else []


def _megacd(path: Path) -> list:
    """The Mega-CD BIOS of a zone, by the SHA-1 the converter knows (megacd_bios.identify)."""
    from . import megacd_bios
    bios = megacd_bios.identify(path)
    return [('megacd_bios', f'{megacd_bios.REGIONS[bios.region]} Mega-CD BIOS {bios.known.version}', (0 if bios.known.checked == 'gate' else 1,), bios.sha256,
             '', False, '' if megacd_bios.refused(bios) else bios.region)]


def _saturn(path: Path) -> list:
    """The Saturn BIOS of a zone; of two of one zone the one its discs get first (Japan 1.01 before 1.00, saturn_bios.find)."""
    from . import saturn_bios
    found = saturn_bios.identify(path)
    if not found:
        return []
    name, digest = found
    zone = saturn_bios.ZONES[digest]
    newer = [other for other in saturn_bios.SUPPORTED if saturn_bios.ZONES[other] == zone]
    return [('saturn_bios', name, (newer.index(digest),), digest, '', False, zone)]


def _amiga_cd(path: Path) -> list:
    from . import amiga_cd32_rom, amiga_kickstart
    found = amiga_cd32_rom.identify(path.read_bytes(), amiga_kickstart._key_beside(path.parent))
    return [(f'{system}_roms', f'{amiga_cd32_rom.NAMES[system][0]}: {role}', (0,), digest, '', False, role) for system, role, digest in found]


def _sizes(*sizes) -> Callable[[int, str], bool]:
    wanted = frozenset(sizes)
    return lambda size, suffix: size in wanted


def _checks() -> dict:
    from . import amiga_cd32_rom, amiga_kickstart, atarist_tos, cdi_rom, cps1_qsound, gba, megacd_bios, pcecd_card, psx_bios, saturn_bios, x68000_media
    return {
        'neogeo': Check(lambda size, suffix: suffix == '.zip', _neogeo),
        'qsound': Check(lambda size, suffix: (suffix == '.zip' and size <= cps1_qsound.MAX_ARCHIVE) or size == cps1_qsound.SIZE,
                        _qsound),
        'gba': Check(_sizes(gba.BIOS_BYTES), _gba),
        'psx': Check(_sizes(psx_bios.BIOS_BYTES), _psx),
        'pcecd': Check(_sizes(pcecd_card.CARD_BYTES), _pcecd),
        'cdi': Check(lambda size, suffix: (suffix == '.zip' and size <= cdi_rom.MAX_ARCHIVE) or size == cdi_rom.ROM_BYTES, _cdi),
        'cdi_dv': Check(lambda size, suffix: (suffix == '.zip' and size <= cdi_rom.MAX_ARCHIVE)
                        or size in (cdi_rom.CARTRIDGE_BYTES, 2 * cdi_rom.CARTRIDGE_BYTES), _cdi_cartridge),
        'megacd': Check(_sizes(megacd_bios.BIOS_BYTES), _megacd),
        'saturn': Check(_sizes(saturn_bios.BIOS_BYTES), _saturn),
        'amiga_cd': Check(_sizes(*(size * count + tag for size, _ in amiga_cd32_rom.IMAGES.values() for count in (1, 2)
                                   for tag in (0, len(amiga_kickstart.CLOANTO_TAG)))), _amiga_cd),
        'kickstart': Check(_sizes(*amiga_kickstart.CANDIDATE_SIZES), _kickstart),
        'tos': Check(_sizes(atarist_tos.TOS_SIZE), _tos),
        'x68000': Check(_sizes(x68000_media.IPL_BYTES, x68000_media.CGROM_BYTES), _x68000),
        'msx_main': Check(_sizes(0x8000), _msx_main),
        'msx_16k': Check(_sizes(0x4000), _msx_16k),
        'msx_kanji': Check(_sizes(0x20000, 0x40000), _msx_kanji),
        'zxs': Check(_sizes(0x4000, 0x8000), _zxs),
        'coleco': Check(_sizes(0x2000), _coleco),
        'cpc': Check(_sizes(0x8000, 0x4000), _cpc),
        'c64': Check(_sizes(0x1000, 0x2000, 0x4000), _c64),
    }


CHECKS = _checks()

# One line per firmware option of the profiles (OptionKey kind 'path'), keyed by its name. A new machine adds its option
# here in the same change: tests/test_machine_registry.py fails for a path option without a recogniser.
RECOGNISERS = {
    'ng_bios': Recogniser(CHECKS['neogeo'], 'neogeo.validate_bios: the MVS BIOS members, by size and CRC'),
    'qsound_rom': Recogniser(CHECKS['qsound'], 'cps1_qsound.validate_dsp_rom: CRC and SHA-1, a file or a ZIP'),
    'gba_bios': Recogniser(CHECKS['gba'], 'gba_bios.kind: the original by its SHA-1, a changed emibios by its layout'),
    'psx_bios': Recogniser(CHECKS['psx'], 'psx_bios.identify: the SHA-1 table of the retail images', target='folder'),
    'pcecd_system_card': Recogniser(CHECKS['pcecd'], 'pcecd_card.identify: the SHA-1 table of the known System Cards'),
    'cdi_player_rom': Recogniser(CHECKS['cdi'], 'cdi_rom.scan: the SHA-1 table of the known player ROMs, a file or a ZIP'),
    'cdi_cartridge_rom': Recogniser(CHECKS['cdi_dv'], 'cdi_rom.cartridge_in: CRC-32 and size of the known images, a file or a ZIP'),
    'megacd_bios': Recogniser(CHECKS['megacd'], 'megacd_bios.identify: the SHA-1 table of the known BIOS files', target='folder'),
    'saturn_bios': Recogniser(CHECKS['saturn'], 'saturn_bios.identify: the SHA-256 of a supported BIOS (MPR-17933, Japan 1.00 and 1.01)', target='folder'),
    'amiga_kickstart': Recogniser(CHECKS['kickstart'], 'amiga_kickstart.scan: the Kickstart header, version by CRC-32',
                                  target='folder'),
    'a1200_kickstart': Recogniser(CHECKS['kickstart'], 'amiga_kickstart.scan: the Kickstart header, version by CRC-32',
                                  target='folder'),
    'cd32_roms': Recogniser(CHECKS['amiga_cd'], 'amiga_cd32_rom.images: the SHA-1 of the two ROMs', target='folder'),
    'cdtv_roms': Recogniser(CHECKS['amiga_cd'], 'amiga_cd32_rom.images: the SHA-1 of the two ROMs', target='folder'),
    'atarist_tos': Recogniser(CHECKS['tos'], 'atarist_tos.identify: the TOS 1.0x header', target='folder'),
    'x68_ipl': Recogniser(CHECKS['x68000'], 'KNOWN_DIGESTS (MAME 0.289 SHA-1)'),
    'x68_cgrom': Recogniser(CHECKS['x68000'], 'KNOWN_DIGESTS (MAME 0.289 SHA-1)'),
    'msx_bios': Recogniser(CHECKS['msx_main'], 'msx_conversion._main_rom: DI, JP and the generation byte'),
    'msx2_bios': Recogniser(CHECKS['msx_main'], 'msx_conversion._main_rom: DI, JP and the generation byte'),
    'msx2plus_bios': Recogniser(CHECKS['msx_main'], 'msx_conversion._main_rom: DI, JP and the generation byte'),
    'msx2_subrom': Recogniser(CHECKS['msx_16k'], 'msx_conversion.own_bios2 with the MSX2 main ROM found',
                              near='msx2_bios', pair=('msx2_bios', 1)),
    'msx2plus_subrom': Recogniser(CHECKS['msx_16k'], 'msx_conversion.own_bios2 with the MSX2+ main ROM found',
                                  near='msx2plus_bios', pair=('msx2plus_bios', 2)),
    'msx2plus_diskrom': Recogniser(CHECKS['msx_16k'], 'msx_conversion.own_diskrom: 16 KiB with an "AB" header',
                                   near='msx2plus_bios'),
    'msx2plus_fmbios': Recogniser(CHECKS['msx_16k'], 'msx_conversion.own_fmbios: the "APRLOPLL" signature',
                                  beside='msx2plus_bios'),
    'msx2plus_kanji': Recogniser(CHECKS['msx_kanji'], 'msx_conversion.own_kanji: 128 or 256 KiB of glyphs',
                                 near='msx2plus_bios'),
    'coleco_bios': Recogniser(CHECKS['coleco'], 'coleco_bios.own_bios: the SHA-256 of the 8 KiB BIOS'),
    'zxs_rom48': Recogniser(CHECKS['zxs'], 'zxs_roms.own_rom: the SHA-256 of the 48K ROM'),
    'zxs_rom128': Recogniser(CHECKS['zxs'], 'zxs_roms.own_rom: the SHA-256 of the 128K pair, or its editor ROM with the BASIC ROM beside it'),
    'cpc_system': Recogniser(CHECKS['cpc'], 'cpc_firmware.identify: SHA-1 of the system ROMs (MAME 0.289), one 32 KiB file or the '
                                            '16 KiB OS half with the BASIC half beside it'),
    'cpc_amsdos': Recogniser(CHECKS['cpc'], 'cpc_firmware.identify: SHA-1 of the AMSDOS ROM (MAME 0.289)'),
    'c64_kernal': Recogniser(CHECKS['c64'], 'c64_firmware.identify_all: SHA-1 of the KERNAL 901227-03, or of the C64C 16 KiB ROM (BASIC then KERNAL)'),
    'c64_basic': Recogniser(CHECKS['c64'], 'c64_firmware.identify_all: SHA-1 of the BASIC 901226-01, or of the C64C 16 KiB ROM (BASIC then KERNAL)'),
    'c64_chars': Recogniser(CHECKS['c64'], 'c64_firmware.identify_all: SHA-1 of the 4 KiB character ROM'),
    'c64_drive': Recogniser(CHECKS['c64'], 'c64_firmware.identify_all: SHA-1 of the 1541 ROM, one 16 KiB file or its two 8 KiB halves of one folder'),
}


def path_options(everything: bool = False) -> tuple:
    """The firmware options of the registered profiles, in registration order: (option name, OptionKey, machine labels, in the
    alphabetical order every list of the window shows, console_menu). Those of machines in development only are left out,
    except with `everything` (the registry's own check)."""
    from .console_menu import alphabetical, menu_label
    from .systems import ALL_PROFILES
    from .systems.registry import in_development
    from .paths import console_options
    shown = [profile for profile in ALL_PROFILES if everything or not in_development(profile)]
    shown = alphabetical(shown)
    found = ((key.name, key, tuple(menu_label(p) for p in shown if key.name in p.option_key_names))
             for _, key in console_options('path'))
    return tuple(entry for entry in found if entry[2])


def missing_recognisers() -> list:
    """The firmware options no recogniser covers (empty when every machine joined the registry)."""
    return [name for name, _, _ in path_options(everything=True) if name not in RECOGNISERS]


# --- the walk ------------------------------------------------------------------------------------------------------------

BIOS_NAMES = ('bios',)                 # a folder of this name next to the chosen one (or next to its `roms` folder)
ROMS_SIBLING_NAMES = ('bios', 'system')   # next to a `roms` folder only: Batocera's `bios`, RetroArch's `system`


def sibling_bios_folders(folder) -> list:
    """The BIOS folders a front-end keeps beside the folder the player chose, to be searched first: when `folder` is a `roms`
    folder or lies inside one, the `bios` and `system` folders next to that `roms` folder (Batocera `<share>/bios`, RetroArch
    `system`); in any case a `bios` folder next to `folder` itself. Folders that are links, that hold the chosen folder or are
    held by it are left out; a folder that cannot be listed is left out too."""
    folder = Path(folder)
    roms = next((place for place in (folder, *folder.parents) if place.name.casefold() == 'roms'), None)
    bases = []
    if roms is not None:
        bases.append((roms.parent, ROMS_SIBLING_NAMES))
    bases.append((folder.parent, BIOS_NAMES))
    found, seen = [], set()
    for base, names in bases:
        if base == folder:
            continue
        try:
            with os.scandir(base) as scanner:
                entries = sorted(scanner, key=lambda e: e.name.casefold())
        except OSError:
            continue
        for entry in entries:
            if entry.name.casefold() not in names or _reparse(entry):
                continue
            try:
                if not entry.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            place = Path(entry.path)
            key = os.path.normcase(str(place))
            if key in seen or place == folder or folder.is_relative_to(place) or place.is_relative_to(folder):
                continue
            seen.add(key)
            found.append(place)
    # `bios` before `system`, whatever the base
    return sorted(found, key=lambda place: (place.name.casefold() != 'bios',))


def hint_folders(root, priority=()) -> list:
    """The folders worth choosing when the file limit stopped the walk: the BIOS folders found beside the chosen one, then the ones
    inside it named `bios` or `system`."""
    root = Path(root)
    found = [Path(place) for place in priority]
    try:
        with os.scandir(root) as scanner:
            found += [Path(e.path) for e in sorted(scanner, key=lambda e: e.name.casefold())
                      if e.name.casefold() in ROMS_SIBLING_NAMES and not _reparse(e) and e.is_dir(follow_symlinks=False)]
    except OSError:
        pass
    return found


@dataclass
class Search:
    root: Path
    priority: list = field(default_factory=list)   # the BIOS folders beside the chosen one, walked first
    hits: dict = field(default_factory=dict)     # option -> [Hit], best first
    files: int = 0           # files looked at
    links: int = 0           # links, junctions and reparse points not followed
    large: int = 0           # files over MAX_FILE_BYTES, not read
    unreadable: int = 0      # folders or files that could not be read
    cancelled: bool = False
    limited: bool = False    # MAX_FILES reached


def _reparse(entry) -> bool:
    """A link, a junction or another reparse point (a cloud placeholder): never followed, never read."""
    try:
        if entry.is_symlink() or (hasattr(entry, 'is_junction') and entry.is_junction()):
            return True
        attributes = getattr(entry.stat(follow_symlinks=False), 'st_file_attributes', 0)
        return bool(attributes & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
    except OSError:
        return True


def _walk(root: Path, result: Search, cancel, progress):
    """The regular files under root (no link followed), with their size; counts what was skipped."""
    pending = [root]
    while pending:
        if cancel is not None and cancel.is_set():
            result.cancelled = True
            return
        folder = pending.pop()
        try:
            with os.scandir(folder) as scanner:
                entries = sorted(scanner, key=lambda e: e.name.casefold())
        except OSError:
            result.unreadable += 1
            continue
        if progress:
            progress(result.files, folder)
        folders = []
        for entry in entries:
            if cancel is not None and cancel.is_set():
                result.cancelled = True
                return
            if _reparse(entry):
                result.links += 1
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    folders.append(Path(entry.path))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                size = entry.stat(follow_symlinks=False).st_size
            except OSError:
                result.unreadable += 1
                continue
            if result.files >= MAX_FILES:
                result.limited = True
                return
            result.files += 1
            if progress and result.files % PROGRESS_EVERY == 0:
                progress(result.files, folder)
            if size > MAX_FILE_BYTES:
                result.large += 1
                continue
            yield Path(entry.path), size
        pending.extend(reversed(folders))


def _order(hits: list) -> list:
    return sorted(hits, key=lambda hit: (hit.rank, str(hit.path).casefold()))


def _by_folder(option: str, hits: list) -> list:
    """The folders holding the images of a machine that reads a folder: one hit per folder, described by what it holds."""
    folders: dict = {}
    for hit in hits:
        folders.setdefault(hit.path.parent, []).append(hit)
    grouped = []
    for folder, inside in folders.items():
        inside = _order(inside)
        best = inside[0].rank
        distinct = {hit.digest for hit in inside}
        roles = list(dict.fromkeys(hit.role for hit in inside))
        grouped.append(Hit(option, folder, '; '.join(roles), (best, -len({h.digest for h in inside if h.rank == best}),
                                                              -len(distinct)),
                           hashlib.sha256('\n'.join(sorted(distinct)).encode()).hexdigest(), roles=tuple(roles)))
    grouped = _order(grouped)
    gathered = _gathered(option, hits)
    return [gathered, *grouped] if gathered else grouped


def _gathered(option: str, hits: list) -> Hit | None:
    """One folder for a machine whose images lie in several (a folder per zone, say), when none of them serves every game the whole
    search could: the converter's own folder of that option, filled with a copy of each image on the player's word
    (firmware_store.copy_into). None when one folder has all of it."""
    by_folder: dict = {}
    for hit in hits:
        if hit.slot:
            by_folder.setdefault(hit.path.parent, set()).add(hit.slot)
    every = set().union(*by_folder.values())
    if not every or any(slots == every for slots in by_folder.values()):
        return None
    from .firmware_store import store_directory
    kept = {}
    for hit in _order(hits):
        kept.setdefault(hit.digest, hit)
    roles = '; '.join(dict.fromkeys(hit.role for hit in kept.values()))
    return Hit(option, store_directory() / option, roles, (-1,), hashlib.sha256('\n'.join(sorted(kept)).encode()).hexdigest(),
               files=tuple(hit.path for hit in kept.values()), roles=tuple(dict.fromkeys(hit.role for hit in kept.values())))


def search(root, cancel=None, progress=None, first=()) -> Search:
    """Walk `root` once and return the candidates of every firmware option, best first. `cancel` is a threading.Event,
    `progress(files, folder)` is called from the walking thread; `first` are folders (outside `root`) walked before it, in this order
    (`sibling_bios_folders`), counted by the same file limit. Never raises for a file: one that cannot be read or
    checked is left out."""
    root = Path(root)
    result = Search(root)
    checks = {}
    recognisers = {name: RECOGNISERS[name] for name, _, _ in path_options() if name in RECOGNISERS}
    for name, recogniser in recognisers.items():
        checks.setdefault(id(recogniser.check), recogniser.check)
    raw: dict = {}
    result.priority = [Path(place) for place in first]

    def files():
        for place in (*result.priority, root):
            yield from _walk(place, result, cancel, progress)
    for path, size in files():
        suffix = path.suffix.casefold()
        for check in checks.values():
            if not check.accepts(size, suffix):
                continue
            try:
                found = check.identify(path)
            except Exception as error:      # a damaged or foreign file is left out, whatever its reader raised
                swallowed('firmware reader', error, *DAMAGED_FILE)
                continue
            for option, role, rank, digest, *ident in found:
                raw.setdefault(option, []).append(Hit(option, path, role, rank, digest, *ident))
    if result.cancelled:
        return result
    chosen = _msx_mains(raw)
    strong = {hit.path for option, hits in raw.items() if RECOGNISERS[option].near is None for hit in hits}
    for option, recogniser in recognisers.items():
        hits = raw.get(option, [])
        anchor = recogniser.near or recogniser.beside
        if anchor is not None:
            mains = _order(raw.get(anchor, []))
            home = mains[0].path.parent if mains else None
            if recogniser.near is not None:
                # The home folder first; when it holds none, any folder that holds one of the machine's main ROMs.
                places = {hit.path.parent for hit in mains}
                hits = [hit for hit in hits if hit.path.parent in places and hit.path not in strong]
                if any(hit.path.parent == home for hit in hits):
                    hits = [hit for hit in hits if hit.path.parent == home]
            if recogniser.pair:
                hits = _paired(hits, mains[0], recogniser.pair[1]) if mains else []
            hits = [Hit(h.option, h.path, h.role, (0 if h.path.parent == home else 1,), h.digest) for h in hits]
        hits = _by_folder(option, hits) if recogniser.target == 'folder' else _order(hits)
        if option in MSX_COMPANIONS:
            hits = _msx_companion(option, hits, raw, chosen)
        if hits:
            result.hits[option] = hits
    return result


def _msx_wanted(machine: tuple) -> dict:
    """{companion option: its digests, preferred first} of one machine set."""
    _, _, sub, disks, music = machine
    wanted = {'msx2_subrom': (sub,), 'msx2plus_subrom': (sub,), 'msx2plus_diskrom': disks, 'msx2plus_fmbios': (music,)}
    return {option: tuple(d for d in digests if d) for option, digests in wanted.items()}


def _msx_mains(raw: dict) -> dict:
    """Rank the main ROMs found by their machine sets (changes `raw`): the set with the most of its files present wins, then the
    table's order; the other known mains follow, then the unknown ones. Of several copies of the winning main ROM, the one with
    the most of its machine's files in its folder comes first (that folder is the home of the rest). {main option: winning set}."""
    chosen = {}
    for option, sets in MSX_SETS.items():
        mains = raw.get(option, [])
        if not mains:
            continue
        companions = [name for name, main in MSX_COMPANIONS.items() if main == option]

        def present(machine, folder=None):
            wanted = _msx_wanted(machine)
            return sum(1 for name in companions
                       if any(hit.ident in wanted[name] and (folder is None or hit.path.parent == folder)
                              for hit in raw.get(name, ())))
        found = [(-present(machine), index, machine) for index, machine in enumerate(sets)
                 if any(hit.ident == machine[1] for hit in mains)]
        if not found:
            continue
        best = min(found, key=lambda entry: entry[:2])[2]
        chosen[option] = best
        ranked = []
        for hit in mains:
            places = [index for index, machine in enumerate(sets) if machine[1] == hit.ident]
            if hit.ident == best[1]:
                rank, name = (0, 0, -present(best, hit.path.parent)), best[0]
            elif places:
                rank, name = (0, 1 + places[0], 0), sets[places[0]][0]
            else:
                ranked.append(Hit(option, hit.path, hit.role, (1, 0, 0), hit.digest, hit.ident))
                continue
            ranked.append(Hit(option, hit.path, f'{hit.role} ({name})', rank, hit.digest, hit.ident, True))
        raw[option] = ranked
    return chosen


def _msx_companion(option: str, hits: list, raw: dict, chosen: dict) -> list:
    """The candidates of a set's other file: the chosen machine's own first (wherever it lies, the home folder before the
    others), then, for the disk ROM, the other known TC8566AF ones, then what the general rules kept (`hits`)."""
    anchor = MSX_COMPANIONS[option]
    machine = chosen.get(anchor)
    if machine is None:
        return hits
    home = _order(raw[anchor])[0].path.parent
    own = _msx_wanted(machine)[option]
    order = list(own)
    if option == 'msx2plus_diskrom':
        order += [digest for other in MSX_SETS[anchor] for digest in other[3] if digest not in own]
    known = []
    for hit in raw.get(option, ()):
        if hit.ident in order:
            role = f'{hit.role} ({machine[0]})' if hit.ident in own else hit.role
            rank = (0, min(order.index(hit.ident), len(own)), 0 if hit.path.parent == home else 1)
            known.append(Hit(option, hit.path, role, rank, hit.digest, hit.ident, True))
    paths = {hit.path for hit in known}
    rest = [Hit(h.option, h.path, h.role, (1, *h.rank), h.digest, h.ident) for h in hits if h.path not in paths]
    return _order(known) + _order(rest)


def _paired(hits: list, main: Hit, generation: int) -> list:
    from .msx_conversion import own_bios2
    kept = []
    for hit in hits:
        try:
            own_bios2(main.path, hit.path, generation)
        except (OSError, ValueError, RuntimeError):
            continue
        kept.append(hit)
    return kept


# --- the review and what is applied ----------------------------------------------------------------------------------

@dataclass
class Line:
    option: str
    label: str               # the option's label (an interface key, or the text)
    machines: tuple          # the machines that read the option
    candidates: tuple        # Hit, best first
    current: str             # the value the option holds now ('' when empty)
    same: bool               # the current value already names the best candidate
    ambiguous: bool          # several different firmware with the same preference: the player chooses
    weak: bool               # found by a check that cannot tell it from other files of its size
    ticked: bool             # the default of its checkbox


def _same_path(value: str, path: Path) -> bool:
    from .paths import selected_bios_path
    chosen = selected_bios_path(value)
    if chosen is None:
        return False
    # Both sides resolved: a folder given in its Windows 8.3 short form (RUNNER~1) is the same folder as its long name.
    return os.path.normcase(str(chosen)) == os.path.normcase(str(Path(path).resolve()))


def _file(value: str) -> bytes:
    """The first 64 KiB of the file an option names, empty when there is none to read."""
    if not value:
        return b''
    try:
        with Path(value).open('rb') as stream:
            return stream.read(0x10000)
    except (OSError, ValueError):
        return b''


def _holds_cbios(option: str, current: dict) -> bool:
    """An MSX field set to C-BIOS: the file itself, or the sub-ROM beside a C-BIOS main ROM (C-BIOS's carries no name)."""
    if not option.startswith('msx') or not str(current.get(option) or '').strip():
        return False
    from .msx_cbios import is_cbios
    names = [option] + ([MSX_COMPANIONS[option]] if option.endswith('_subrom') else [])
    return any(is_cbios(_file(str(current.get(name) or '').strip())) for name in names)


def present(option: str, value) -> bool:
    """Whether the firmware option holds a path that exists (a file, or a folder with something in it): « already set », whatever the
    search found. The conversion makes its own checks; a file the converter's check does not know is still the player's choice. One ROM
    of two that go together is not (`incomplete`): no game can be made with it."""
    return _exists(value) and not incomplete(option, value)


def _exists(value) -> bool:
    from .paths import selected_bios_path
    try:
        path = selected_bios_path(value)
        if path is None:
            return False
        if path.is_dir():
            return any(path.iterdir())
        return path.is_file()
    except (OSError, ValueError):
        return False


def lacks(option: str, roles) -> bool:
    """Whether an option that needs several images at once (firmware_back.SEVERAL: the Amiga CD32's two ROMs, the CDTV's) has fewer among `roles`."""
    from .firmware_back import SEVERAL
    return len(set(roles)) < SEVERAL.get(option, 0)


def _roles_at(option: str, path: Path) -> set:
    """The images of `option` in a folder, or in a file and beside it: what its conversion reads (amiga_cd32_rom.chosen)."""
    from .firmware_store import _recognised
    check = RECOGNISERS[option].check
    return {hit[1] for item in _recognised(option, path if path.is_dir() else path.parent) if item.name.casefold() != 'rom.key'
            for hit in check.identify(item) if hit[0] == option}


def incomplete(option: str, value) -> bool:
    """Whether the option names a place that exists and holds only a part of the images it needs together, or none: no conversion can use it."""
    from .firmware_back import SEVERAL
    from .paths import selected_bios_path
    if option not in SEVERAL or not _exists(value):
        return False
    try:
        return lacks(option, _roles_at(option, selected_bios_path(value)))
    except OSError:
        return False


def holds(option: str, value) -> bool:
    """Whether the path is firmware the option's own check recognises (a file, or a folder holding such files; all of them where several go together)."""
    from .paths import selected_bios_path
    recogniser = RECOGNISERS.get(option)
    try:
        path = selected_bios_path(value)
        if path is None or recogniser is None or incomplete(option, value):
            return False
        if path.is_dir():
            if recogniser.target != 'folder':
                return False
            from .firmware_store import _recognised
            return any(item.name.casefold() != 'rom.key' for item in _recognised(option, path))
        if not path.is_file():
            return False
        size = path.stat().st_size
        if size > MAX_FILE_BYTES or not recogniser.check.accepts(size, path.suffix.casefold()):
            return False
        return any(hit[0] == option for hit in recogniser.check.identify(path))
    except Exception as error:
        swallowed('firmware reader', error, *DAMAGED_FILE)
        return False


def review(result: Search, current: dict) -> tuple[list, list]:
    """The lines to show, machine by machine and option by option, and the (label, machines) of the options nothing was
    found for. An option the player already set is never ticked by default (C-BIOS in an MSX field is not a choice to keep);
    an ambiguous one neither, nor a part of images that go together (`lacks`: the CDTV's Kickstart 1.3 is every Amiga 500's). A field that
    names such a part counts as not set: no game can be made with it."""
    lines, missing = [], []
    for name, key, machines in path_options():
        candidates = tuple(result.hits.get(name, ()))
        if not candidates:
            if not present(name, current.get(name)):
                missing.append((key.label or name, machines))
            continue
        value = str(current.get(name) or '').strip()
        best = candidates[0].rank
        ambiguous = len({hit.digest for hit in candidates if hit.rank == best}) > 1
        weak = (RECOGNISERS[name].near is not None and not candidates[0].known
                and len({hit.digest for hit in candidates}) > 1)
        same = bool(value) and _same_path(value, candidates[0].path)
        free = not value or _holds_cbios(name, current) or incomplete(name, value)
        part = lacks(name, candidates[0].roles)
        main = MSX_COMPANIONS.get(name)
        if free and main and name != 'msx2plus_fmbios':
            # A sub-ROM or disk ROM goes with its main ROM: none is ticked when the player keeps a main ROM of their own that is
            # not the one proposed.
            kept = str(current.get(main) or '').strip()
            if kept and not _holds_cbios(main, current):
                proposed = result.hits.get(main)
                free = bool(proposed) and hashlib.sha256(_file(kept)).hexdigest() == proposed[0].digest
        lines.append(Line(name, key.label or name, machines, candidates, value, same, ambiguous, weak,
                          ticked=free and not ambiguous and not weak and not part))
    return lines, missing


def to_apply(lines: list, ticked: dict, chosen: dict, gather: dict | None = None) -> dict:
    """{option: path} for the ticked lines only, with the candidate the player chose (index into its candidates). `gather` receives
    {option: files} of the candidates to make from several folders."""
    values = {}
    for line in lines:
        if not ticked.get(line.option):
            continue
        index = chosen.get(line.option, 0)
        if not 0 <= index < len(line.candidates):
            index = 0
        values[line.option] = str(line.candidates[index].path)
        if gather is not None and line.candidates[index].files:
            gather[line.option] = line.candidates[index].files
    return values
