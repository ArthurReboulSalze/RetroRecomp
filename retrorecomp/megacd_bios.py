"""The Mega-CD's BIOS, as the player gives it, identified by its hash (Retro-Recomp's own code, MIT; no BIOS byte is stored here).

The BIOS is the machine's firmware: 128 KiB that boots the disc, with the services (drive, backup memory) every game calls. The rule of
every machine applies: the player's own file, checked by its hash, never shipped. Each zone has its own: a disc boots on the BIOS of its
zone, and a BIOS refuses a console of another zone, so the converter asks for the BIOS of the disc's own zone (megacd.py).

The table lists the images the converter knows by hash (a hash is a number about a file, never its content), with what was measured of each
(`checked`). Nothing is inferred from a name or a size alone: a file that is not in the table is refused with its size and SHA-1, so that
an entry can be added after it has been run.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

BIOS_BYTES = 128 * 1024
REGIONS = {'us': 'US', 'eu': 'European', 'jp': 'Japanese'}


@dataclass(frozen=True)
class KnownBios:
    sha1: str
    version: str
    region: str           # 'us', 'eu' or 'jp'
    checked: str          # 'gate' (it booted in the engine: the gate of 2 December 2026, or a disc since), 'untried' (known by hash only)


# The SHA-1 values of MAME 0.289's software definitions (segacd, segacd2, megacd, megacd2, megacdj, megacd2j); the three `gate` files were hashed by the project too.
KNOWN = (
    KnownBios('5adb6c3af218c60868e6b723ec47e36bbdf5e6f0', '2.00w', 'us', 'gate'),
    KnownBios('f4f315adcef9b8feb0364c21ab7f0eaf5457f3ed', '1.10', 'us', 'untried'),
    KnownBios('5a8c4b91d3034c1448aac4b5dc9a6484fce51636', '2.00', 'us', 'untried'),
    KnownBios('328a3228c29fba244b9db2055adc1ec4f7a87e6b', '2.11x', 'us', 'untried'),
    KnownBios('f891e0ea651e2232af0c5c4cb46a0cae2ee8f356', '1.00', 'eu', 'gate'),
    KnownBios('939f173cadc41e996a3c34498da1bf55e7e18ff8', '2.00', 'eu', 'untried'),
    KnownBios('67bf3970ca5a05fd5ce3d6c446789c5d971b98a4', '2.00w', 'eu', 'untried'),
    KnownBios('aa4bb1803b06714fbc04d8a209161876796dd511', '2.11x', 'eu', 'untried'),
    KnownBios('4846f448160059a7da0215a5df12ca160f26dd69', '1.00p', 'jp', 'gate'),
    KnownBios('f30d109d1c2f7c9feaf38600c65834261db73d1f', '1.00c', 'jp', 'untried'),
    KnownBios('27d11c3836506f01ee81cd142c0cd8b51abebbd2', '1.00g', 'jp', 'untried'),
    KnownBios('d60cb5a53f26d6b13e354bc149217587f2301718', '1.00l', 'jp', 'untried'),
    KnownBios('e13666c76fa0a2e94e2f651b26b0fd625bf55f07', '1.00o', 'jp', 'untried'),
    KnownBios('bbf729a1aaa1667b783749299e1ad932aaf5f253', '1.00s', 'jp', 'untried'),
    KnownBios('204758d5a64c24e96e1a9fe6bd82e1878fef7ade', '1.11', 'jp', 'untried'),
    KnownBios('4d1251a6973d932e734ae5e8c6b9b55eb40e4143', '2.00c', 'jp', 'untried'),
    # Three dumps beyond MAME's lists, hashed from the owner's own files (7 December 2026); version and zone from each file's header
    # (« BR 0000nn-x.yy », the date line and the zone letter): the Aiwa CSD-G1M (BR 000008, 1993.MAY, J), a Mega-CD EEPROM without
    # a label (BR 000002, 1992.APR, J) and a Mega-CD 2 of Europe (BR 000007, 1993.JUN, E).
    KnownBios('219d284dcf63ce366a4dc6d1ff767a0d2eea283d', '2.11', 'jp', 'gate'),   # booted Final Fight CD and AX-101 (Japan), 7 Dec 2026
    KnownBios('ed8e03365685715cbd0a5df13284a060c1728733', '1.11', 'jp', 'untried'),
    KnownBios('9de4eda59f544db2d5fd7e6514601f7b648d8eb4', '2.11', 'eu', 'untried'),
)
BY_SHA1 = {bios.sha1: bios for bios in KNOWN}
MAX_FILES = 256


class BiosError(ValueError):
    pass


@dataclass(frozen=True)
class Bios:
    path: Path
    sha256: str
    known: KnownBios

    @property
    def region(self) -> str:
        return self.known.region

    def metadata(self) -> dict:
        return {'name': self.path.name, 'sha256': self.sha256, 'sha1': self.known.sha1, 'version': self.known.version,
                'region': self.known.region, 'checked': self.known.checked}

    def data(self) -> bytes:
        return self.path.read_bytes()


def identify(path: Path) -> Bios:
    """The BIOS this file is, or a BiosError that says why it is not one the converter knows."""
    path = Path(path)
    size = path.stat().st_size
    if size != BIOS_BYTES:
        raise BiosError(f'{path.name}: a Mega-CD BIOS is {BIOS_BYTES} bytes, this file has {size}')
    data = path.read_bytes()
    sha1 = hashlib.sha1(data).hexdigest()
    known = BY_SHA1.get(sha1)
    if known is None:
        raise BiosError(f'{path.name}: not a Mega-CD BIOS the converter knows (SHA-1 {sha1})')
    return Bios(path, hashlib.sha256(data).hexdigest(), known)


def candidates(option) -> list[Bios]:
    """Every BIOS the option names: a file, or the files directly in a folder. Empty when there is none; a single named file that is not a
    known BIOS raises, a file in a folder is only passed over."""
    path = Path(option)
    if not path.is_dir():
        return [identify(path)]
    found = []
    for file in sorted(path.iterdir())[:MAX_FILES]:
        try:
            if file.is_file() and file.stat().st_size == BIOS_BYTES:
                found.append(identify(file))
        except (BiosError, OSError):
            continue
    return found


# The first Mega-CD's Japanese BIOS files seen starting Japanese discs from their control panel (docs/MEGACD.md, 15 December 2026): the panel
# waits for a VRAM fill before its first word in word RAM, and the fill now takes its time (megacd_patches.FILL). The others stay refused.
PANEL_STARTS = frozenset({
    '4846f448160059a7da0215a5df12ca160f26dd69',   # 1.00p: Final Fight CD, AX-101, Aisle Lord, Battle Fantasy (Japan)
    '204758d5a64c24e96e1a9fe6bd82e1878fef7ade',   # 1.11: Final Fight CD (Japan) to its introduction
    'f30d109d1c2f7c9feaf38600c65834261db73d1f',   # 1.00c: Final Fight CD (Japan) to its introduction
})


def first_model(bios: Bios) -> bool:
    """A Japanese BIOS of the first Mega-CD (1.xx); the Mega-CD 2 generation (2.00 and later) starts Japanese discs from its title."""
    return bios.region == 'jp' and not bios.known.version.startswith('2')


def refused(bios: Bios) -> bool:
    """A first-model Japanese BIOS not seen starting a disc: its control panel took no input in the engine (7 December 2026), so it is refused
    with a sentence rather than given a game that stops at its panel."""
    return first_model(bios) and bios.known.sha1 not in PANEL_STARTS


def choose(option, region: str) -> Bios | None:
    """The BIOS of this zone among those the option names: for a Japanese disc a Mega-CD 2 BIOS first (it starts discs from its title, the
    first model from its control panel), then one the engine booted, else the first of the table. None when there is none."""
    of_zone = [bios for bios in candidates(option) if bios.region == region]
    return min(of_zone, key=lambda bios: (refused(bios), first_model(bios), bios.known.checked != 'gate', KNOWN.index(bios.known)),
               default=None)
