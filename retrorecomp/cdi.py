"""Philips CD-i input: the player's disc, read in place and never changed (Retro-Recomp's own code, MIT).

The game's identity (`CdiInput.sha256`, the report's rom.sha256, the library key) is the digest of the disc as raw sectors
(`psx_disc.Disc.digest`, the common reader's): a CHD and the CUE/BIN set it was made from are the same game. It reads the whole disc,
so it is computed once, when the conversion asks for it. The player ROM is firmware, not part of the game: what the export depends on
besides the disc is the ROM's hash (`machine_identity`).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import hashlib
import json
from pathlib import Path

from . import cdi_disc, cdi_rom
from .core import ConversionError


def _look(path: Path) -> tuple:
    """(what `recognise` says of a file, what it holds: 'data', 'audio' or None when it cannot be opened, why the player could not
    carry it as a later disc of a game: None when it can). One opening."""
    path = Path(path)
    if path.suffix.lower() not in cdi_disc.EXTENSIONS:
        return None, None, 'not a disc image the CD-i reader knows'
    try:
        disc = cdi_disc.open_disc(path)
    except (cdi_disc.DiscError, OSError, ValueError) as error:
        return None, None, str(error).removeprefix(f'{path.name}: ')
    try:
        holds = 'audio' if cdi_disc.psx_disc.audio_only(disc) else 'data'
        # A later disc goes in as long as it is read in raw 2,352-byte sectors: a CD-i disc, a soundtrack, a film disc alike.
        why = None if all(track.mode in ('AUDIO', 'MODE1/2352', 'MODE2/2352') for track in disc.tracks) else cdi_disc.LOST_SUBHEADERS
        try:
            reason = cdi_disc.refusal(disc)
            if reason is not None:
                return cdi_disc.Refusal(reason.key, f'{path.name}: {reason}.'), holds, why
            cdi_disc.identity(disc)
        except (cdi_disc.DiscError, OSError, ValueError):
            return None, holds, why
        return True, holds, why
    finally:
        disc.close()


def recognise(path: Path):
    """None: not a CD-i disc (left to the other machines). True: a CD-i disc. A cdi_disc.Refusal: a CD-i file that cannot be converted
    (why)."""
    return _look(path)[0]


def set_members(path: Path) -> list[Path]:
    """The discs of a playlist, in order (a player's own M3U, or the one the queue writes for the discs of one game:
    rom_sources.disk_sets). A zipped disc is read as its sheet unpacked."""
    from .disc_zip import disc_path
    return [disc_path(member) for member in cdi_disc.psx_disc.read_m3u(path)]


def _why_not(path: Path) -> str:
    """The reason the reader has against a disc `recognise` did not claim."""
    try:
        disc = cdi_disc.open_disc(path)
        try:
            cdi_disc.identity(disc)
        finally:
            disc.close()
    except (cdi_disc.DiscError, OSError, ValueError) as error:
        return str(error).removeprefix(f'{path.name}: ')
    return 'not a CD-i disc'


class SetClaim(tuple):
    """What the CD-i says of a set it takes: the discs its game will not hold, as (number, name, why). True even when there is none."""
    def __bool__(self):
        return True


def claims_set(paths):
    """Whether the numbered discs of one name (in their order) are one CD-i game: a SetClaim, or False. Not when one of them is another
    machine's (it holds data and no CD-i program), nor when the first is a disc the player cannot start from (a CD-i disc that cannot
    be converted while a later one can, or an audio CD): then each is queued on its own, as before. An unreadable disc does not undo the
    set: alone, it would name no machine. Each disc is opened once at most, and another machine's set costs its first disc alone."""
    verdicts, left_out = [], []
    for number, path in enumerate(paths, 1):
        verdict, holds, why = _look(path)
        if verdict is None and holds == 'data':
            return False
        if number == 1:
            first_audio = holds == 'audio'
        elif why is not None:
            left_out.append((number, Path(path).name, why))
        verdicts.append(verdict)
    if not verdicts or all(verdict is None for verdict in verdicts):
        return False
    if verdicts[0] is None:
        claimed = not first_audio
    else:
        claimed = verdicts[0] is True or True not in verdicts
    return SetClaim(left_out) if claimed else False


def recognise_set(path: Path, *, marked: bool = False):
    """`recognise` for the discs of one game: True when it starts from the first (a later disc that cannot be read is left out of it,
    and named: `read_input`), else the refusal, which names the disc at fault. None when no disc is a CD-i disc (a playlist the queue
    did not write for the CD-i)."""
    try:
        members = set_members(path)
    except (cdi_disc.DiscError, OSError, ValueError) as error:
        return cdi_disc.Refusal('cdi_set', f'{error}.') if marked else None
    count, verdict = len(members), recognise(members[0])
    if verdict is True:
        return True
    if verdict is not None:
        return cdi_disc.Refusal(verdict.key, f'Disc 1 of {count}, {verdict}')
    if not marked and all(recognise(member) is None for member in members[1:]):
        return None
    return cdi_disc.Refusal('cdi_set', f'Disc 1 of {count}, {members[0].name}: {_why_not(members[0])}.')


@dataclass
class CdiInput:
    path: Path
    size: int
    title: str
    identity: cdi_disc.DiscIdentity
    later: tuple = ()        # the other discs of a game on several (`path` is the first, the one the game starts from)
    left_out: tuple = ()     # the discs of its set the game does not hold, as (number, name, why)

    @property
    def members(self) -> tuple:
        return (self.path, *self.later)

    @property
    def discs(self) -> int:
        return 1 + len(self.later)

    @cached_property
    def disc_digests(self) -> tuple:
        """Each disc's digest, in order (every disc is read whole, once)."""
        out = []
        for member in self.members:
            disc = cdi_disc.open_disc(member)
            try:
                out.append(disc.digest())
            finally:
                disc.close()
        return tuple(out)

    @property
    def disc_sha256(self) -> str:
        """The first disc's digest: what the reviewed rows about a disc are keyed by (its menus, its help lines)."""
        return self.disc_digests[0]

    @cached_property
    def sha256(self) -> str:
        """The game's identity: the disc's digest, or for a game on several discs one made of all of theirs, in order."""
        if not self.later:
            return self.disc_sha256
        key = hashlib.sha256(b'rr-cdi-game\0')
        for digest in self.disc_digests:
            key.update(digest.encode() + b'\0')
        return key.hexdigest()

    @property
    def game_key(self) -> str:
        return self.sha256

    @property
    def region(self) -> str | None:
        return None          # the label does not say: PAL or NTSC is an option of the machine (docs/CDI.md)

    def metadata(self) -> dict:
        return {'name': self.path.name, 'path': str(self.path), 'sha256': self.sha256, 'size': self.size,
                'format': self.identity.container, 'system': 'cdi', **self.identity.metadata()}


def read_input(path) -> CdiInput:
    """The disc of a file, or the discs of a set (an M3U), all of which go into the game."""
    path = Path(path)
    later, left_out = [], []
    if path.suffix.lower() == '.m3u':
        verdict = recognise_set(path, marked=True)
        if verdict is not True:
            raise ConversionError(str(verdict))
        members = set_members(path)
        path = members[0]
        for number, member in enumerate(members[1:], 2):
            why = _look(member)[2]
            if why is None:
                later.append(member)
            else:
                left_out.append((number, member.name, why))
    try:
        identity = cdi_disc.describe(path)
        size = sum(file.stat().st_size for member in (path, *later) for file in cdi_disc.files_of(member))
    except (cdi_disc.DiscError, OSError) as error:
        raise ConversionError(f'{path.name}: {error}') from None
    return CdiInput(path, size, identity.title or path.stem, identity, tuple(later), tuple(left_out))


def player_rom(option) -> cdi_rom.PlayerRom | None:
    """The player's own ROM (a file, a ZIP or a folder in the option), or None when there is none: the conversion then refuses, no ROM
    is ever invented."""
    return cdi_rom.choose([Path(option)]) if option else None


def machine_identity(option, cartridge_option=None, item=None) -> str:
    """What the export depends on besides the disc: the player ROM chosen (its hash), or none; and, for a game whose disc holds MPEG
    video only, the Digital Video cartridge's ROM found (`cartridge_option`, or beside the player ROM). Every other game's identity is
    the same with and without that ROM."""
    rom = player_rom(option)
    tag = f'rom:{rom.sha256}' if rom else 'rom:none'
    cartridge = cdi_rom.cartridge(cartridge_option, option)
    if cartridge is not None and item is not None and holds_video(item.path, item.sha256):
        tag += f' dv:{cartridge.sha256}'
    return hashlib.sha256(b'rr-cdi-machine\0' + tag.encode()).hexdigest()


VIDEO_NAME = 'cdi-video.json'       # beside the other things the data folder remembers: {a game's digest: whether it holds MPEG}


def holds_video(path, sha256: str) -> bool:
    """Whether a game's discs hold MPEG video or sound (cdi_static.video_sectors), read whole once per game and remembered by its
    digest. Asked only when a cartridge ROM is in hand; a disc that cannot be read holds none here (its conversion says why)."""
    from . import cdi_static
    from .disc_zip import disc_path
    from .library import atomic_json
    from .paths import data_directory
    store = data_directory() / VIDEO_NAME
    try:
        known = json.loads(store.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        known = {}
    if isinstance(known, dict) and isinstance(known.get(sha256), bool):
        return known[sha256]
    try:
        found = any(cdi_static.disc_holds_video(member) for member in read_input(disc_path(Path(path))).members)
    except (ConversionError, cdi_disc.DiscError, OSError, ValueError):
        return False
    try:
        store.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(store, (known if isinstance(known, dict) else {}) | {sha256: found})
    except OSError:
        pass                        # read again next time
    return found
