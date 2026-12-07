"""Local X68000 converter inputs; no firmware or game is downloaded."""
from dataclasses import dataclass
import hashlib
import importlib.util
import json
from pathlib import Path
from .paths import ROOT, ASSETS, selected_bios_path
from .x68000_media import DISK_EXTENSIONS, identify_disk as read_disk, build_manifest, MachineConfig


def developer_available():
    """True when this installation carries the X68000 converter files.

    The machine sources themselves (hissorii/px68k, Geolith, GenesisRecomp)
    are fetched at their pinned revisions on first conversion, like the other
    profiles' dependencies; firmware and disks always come from the user.
    """
    bundled = all((ASSETS / name).is_file() for name in (
        'native/x68000_native/CMakeLists.txt', 'native/x68000_reference/CMakeLists.txt',
        'native/x68000_machine/base74/musashi/m68kconf.h', 'tools/x68000_base74.py'))
    if not bundled:
        return False
    # The generators run inside the converter's own Python.
    try:
        return importlib.util.find_spec('tools.x68000_native') is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True)
class X68000Input:
    path: Path
    disks: tuple[Path, ...]
    sha256: str
    size: int
    title: str

    @property
    def game_key(self):
        """The one identity of a game: the hash of its ordered disk set.

        It is the report's rom.sha256, the export's marker, the collection's and the queue's key, and (since
        1.6.0) the key of the library entry and of the runtime feedback. It does not depend on the player's
        IPL, font ROM or RAM size: those name the machine (X68000Manifest.sha256), which keeps its states, its
        saved data and its own observations beneath the game."""
        return self.sha256

    def metadata(self):
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'disks': [str(p) for p in self.disks], 'system': 'x68'}


def read_input(path):
    path = Path(path).resolve(strict=True)
    if path.suffix.casefold() in DISK_EXTENSIONS:
        disk = read_disk(path)
        return X68000Input(path, (path,), disk.sha256, disk.size, path.stem)
    if path.suffix.casefold() != '.m3u':
        raise ValueError('X68000 accepts DIM/XDF or an explicit M3U disk set; command files are never executed.')
    if path.stat().st_size > 32768:
        raise ValueError('X68000 playlist exceeds 32 KiB.')
    disks = []
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'): continue
        if '\x00' in line or '://' in line:
            raise ValueError('Only local disk paths are accepted in an X68000 playlist.')
        value = Path(line)
        disks.append((value if value.is_absolute() else path.parent / value).resolve(strict=True))
    if not 1 <= len(disks) <= 10 or len(set(disks)) != len(disks):
        raise ValueError('An X68000 set requires one to ten distinct disks.')
    records = [read_disk(p) for p in disks]
    # Single disk and one-disk playlist identify the same game.
    identity = records[0].sha256 if len(records) == 1 else hashlib.sha256(
        ('x68000-disk-set-v1\0' + '\0'.join(d.sha256 for d in records)).encode()).hexdigest()
    return X68000Input(path, tuple(disks), identity, sum(d.size for d in records), path.stem)


def machine(path, ipl, cgrom, ram=2):
    source = read_input(path)
    ipl, cgrom = selected_bios_path(ipl), selected_bios_path(cgrom)
    if not ipl or not cgrom:
        raise ValueError('Select your IPL (iplrom.dat) and font ROM (cgrom.dat) in Options → Sharp X68000.')
    if ram not in (2, 4): raise ValueError('This X68000 profile accepts 2 or 4 MiB RAM.')
    manifest = build_manifest(source.disks, ipl, cgrom,
        config=MachineConfig(ram_bytes=ram*1024*1024), initial_drives=(0, 1 if len(source.disks)>1 else None))
    return source, manifest


def automatic_disk_changes(source):
    """Every multi-disk set answers the guest's own disk requests.

    The runtime policy (native/x68000_reference/media_session.c) acts only on
    a drive the guest ejected and then polls or blinks, or an empty drive it
    blinks; it tries the next disks of the ordered set and moves on when the
    guest ejects a refused one. No title, size or exact-set rule is involved,
    and the player keeps manual control. A single disk has nothing to change.
    """
    return len(source.disks) > 1


MOUSE_LIST = 'native/x68000_reference/mouse_games.json'


def listed_mouse(source):
    """True or False for a reviewed exact disk set, None when it is not listed.

    The list covers a finite collection measured by its own mouse reads, then
    reviewed; other sets and revisions fall back to observing their code.
    """
    try:
        games = json.loads((ASSETS / MOUSE_LIST).read_text(encoding='utf-8'))['games']
        value = games[source.sha256]['mouse']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return value if isinstance(value, bool) else None


PAD_KEYS_LIST = 'native/x68000_reference/pad_keys.json'


def listed_pad_keys(source):
    """{control name: key label} for a reviewed exact disk set whose controls are keys, else {}.

    The names and labels are those of the X68000's host table (rrhk_x68k.inc), which turns them into the pad's default keys;
    a value that is not plain ASCII text (the payload writes it as a C string) is left out, and a list that cannot be read
    gives nothing.
    """
    try:
        keys = json.loads((ASSETS / PAD_KEYS_LIST).read_text(encoding='utf-8'))['games'][source.sha256]['keys']
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(keys, dict):
        return {}
    plain = lambda text: isinstance(text, str) and text.isascii() and text.isprintable() and text != ''
    return {name: label for name, label in keys.items() if plain(name) and plain(label)}


# Fewer executed reads than this are polling, not play: the reviewed sets
# with mouse controls read the mouse at least this often on the mouse route.
MOUSE_GAME_READS = 1000
# IOCS calls that read the mouse: _MS_GETDT, _MS_CURGT, _MS_OFFTM, _MS_ONTM.
# _MS_INIT and _MS_CUROF alone only hide the pointer, as most games do.
MOUSE_READS = frozenset((0x74, 0x75, 0x78, 0x79))
# The mouse's serial line, SCC channel B: command $E98001 and data $E98003,
# also reached by word accesses at $E98000/$E98002 (Lemmings, Populous).
# Channel A from $E98004 is the RS-232C port and is not counted.
MOUSE_PORTS = frozenset(('00e98000', '00e98001', '00e98002', '00e98003'))


def mouse_reads(record):
    """(present, executed) mouse reads in one route's observations.

    Two ways are recognized: the IOCS macro, `moveq #call,d0` followed by
    `trap #15`, and RAM code naming the mouse's serial channel as an address,
    as games with their own mouse driver do (the IPL's handler runs from ROM
    and is not counted). Present includes code found by static expansion that
    has not run yet; executed counts its hits during that route. No title or
    exact-set rule is involved.
    """
    words = {row['pc']: row['words'].lower() for row in record['variants']}
    hits = {row['pc']: row.get('hits', 0) for row in record['variants']}
    sites = [pc + 2 for pc, word in words.items()
             if len(word) == 4 and word[:2] == '70' and int(word[2:], 16) in MOUSE_READS
             and words.get(pc + 2) == '4e4f']
    # Addresses are whole extension words, never a match across two words.
    sites += [pc for pc, word in words.items() if pc < 0xc00000 and
              any(word[i:i + 8] in MOUSE_PORTS for i in range(4, len(word) - 7, 4))]
    return bool(sites), sum(hits.get(site, 0) for site in sites)


