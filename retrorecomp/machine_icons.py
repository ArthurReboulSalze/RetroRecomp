"""The machine's own icon, for a game that has no cover (or for every game, when the player asks): docs/BOXART.md.

The icons are Arthur's public set (github.com/ArthurReboulSalze/retro-machines-icons, MIT). One PNG a machine is
fetched from the pinned commit below, checked against its pinned SHA-256 and kept in the cover cache; a file that
does not match is never used. Nothing here fails or holds up a conversion: offline, in a test run, or past the short
wait, the answer is None and the caller falls back to Retro-Recomp's icon.
"""
from __future__ import annotations

import hashlib
import threading
import urllib.parse

from . import cover_sources
from .paths import data_directory, load_preferences, running_tests

COMMIT = 'ad1335d0343ea4a15a6d7c122b71e9804d8ad790'
BASE_URL = f'https://raw.githubusercontent.com/ArthurReboulSalze/retro-machines-icons/{COMMIT}/png/'
MAX_BYTES = 1024 * 1024         # the largest of the set is 350 KB
WAIT_SECONDS = 5.0              # the most a conversion waits, once a machine: later games read the cache
# The player's choice « the machine's icon for every game » (datas/preferences, the window's Options). It is read here
# and is no part of a game's request: changing it asks for no reconversion.
PREFERENCE = 'machine_icon_always'

# Machine id -> (file of the set, SHA-256). The set's Commodore 64 icon waits for that machine.
# tests/test_machine_icons.py fails when a profile has none and is not named there.
ICONS = {
    'sms': ('Master-System.png', '4a7236bf1b8dd231f9756335bf61065296d1526b1b647416b02258a8e145df4b'),
    'gg': ('Game-Gear.png', 'b5dbb878aa251de4b2aa405415ff466523a73ead163ddab28404b7e44a47d3ba'),
    'gb': ('Game-Boy.png', '7b902228061a6ce1346a9c1dcc6e8c78a8e673201af28724e0e8dfe5ed07d056'),
    'gbc': ('Game-Boy-Color.png', '134e74287abee2ca6a4a2192ce1a10bd34fd6920d7af242e1064784bf87036c8'),
    'gba': ('Game-Boy-Advance.png', '96862f33a355f0ff37557dccaf0e13ec344857b00eda973c396d272771bedb41'),
    'nes': ('NES.png', 'f2fc2a428f48dcbed89ffc2ee8f92a498df62fea17d47955fa07e30aed66e40f'),
    'snes': ('Super-Nintendo.png', '51d2e3771c6bcb604a5da1d1d8c909ff0dd8ecf17e25d8a4632bd96608fe1fc6'),
    'n64': ('Nintendo-64.png', 'ba019bc151427628039607c95c474ad0c17294002d6edea78cb162d3acc7c232'),
    'md': ('Mega-Drive.png', '3d8e9c2fa5ccccc7e1ceeee43f84ca4efd0f6ef9cfdc03bf7fe250ea66c39d2e'),
    'megacd': ('Mega-CD.png', '14a9d032e5f4de852b1ba6cc276ea792368701766afdb3f18f106373092753aa'),
    's32x': ('32X.png', '4a001eae84195f4ec71ab440f6770835e9ee4fa9c2c681931166971bc3b528f0'),
    'saturn': ('Saturn.png', 'da396e9c985db1f6e67864eac06e1ac7f63955360c64b64919609acda3eacac7'),
    'cdi': ('CD-i.png', 'e43f19614a5f7cdcab5cd983be2cc240498189f2d907d8244d623cdfffc47fa0'),
    'sys18': ('System-18.png', '2bbbc45830972d788aa15b78b2ea7765d831474482ebc52cbc8463161d0e17e6'),
    'sg1000': ('SG-1000.png', '942e88f7423bad5f3ac488045c4762974605ea2957336a4f34f64098b5a577ec'),
    'coleco': ('ColecoVision.png', '12d0f943e5fefe02431e0f5502d6932e50e7d9bb39fb313afdfdd4881806e58e'),
    'pce': ('PC-Engine.png', '419f0a20804632419b243491d6bf34e3305f929e7d1d7188d8158174273badb1'),
    'pcecd': ('PC-Engine-CD.png', '7bbd427f38781ee373d44e48c3e776c171fac3fd8d7bf86337acd8a2b217ebc5'),
    'psx': ('PlayStation.png', '8ef26e7aea0a83a1462dbdff516ec6fbbe96f4816422e12aeb12c4738d66512a'),
    'ng': ('Neo-Geo.png', '2b666dc6aefa2d259f3fa3c68e95d7ff7370930b8bddade4d5be1b4b8de27c26'),
    'cps1': ('CPS-1.png', 'e87568f425ed27472f340572994c37bb03720cf65414b4de54e204df38cd87d1'),
    'cps2': ('CPS-2.png', 'ffba99f182efcb1f70979786c4ca0ee5180c91f1691f2da42bf314b770de7b2e'),
    'sys16': ('System-16.png', 'bce3a83dc791756fd98fd8c51c4aed5f08628dd35f6a98cf9878a2b2502685da'),
    'sys24': ('System-24.png', 'c4b03e10ec60114aeab9a5f0354b438a323b25c56d450822097e85b0cbe22cda'),
    'sys32': ('System-32.png', 'd150df5e7b8d48339619b845084369e0df33b17f51c8901fcc7e05697fdfeb76'),
    'xboard': ('X-Board.png', '231c6770c1defd15ac2fc80adcb3e6e91097e50f2dba99756f0d0f7985bbc261'),
    'yboard': ('Y-Board.png', 'e97e1555dac3df0678ffd08ad9ebb1107f34e6c0f6e690c3417e7bc701360959'),
    'gx400': ('GX400.png', 'd9f3bcba50eb70de2e1a9db171ccb02861c86bd412cd1d9da64e23c4898587f0'),
    'konami': ('Konami-68000.png', '9b5278329466e3efd880119aed04609e75c9681a4227ad621a2139d3a674c3a9'),
    'amiga': ('Commodore-Amiga.png', 'a60e3cf3acc306c84a76cdd77680342c21d6adfdd8930b775ccf117e9752b43e'),
    'a1200': ('Commodore-Amiga-1200.png', '580eb317d7fe2caa44a2bb7475902f40c7fec43090fc6a9be18677b2a27e50a3'),
    'atarist': ('Atari-ST.png', '177fbadf5cfb96e097b05980e65798c264d75394d79b57ce07df9f177f1ee90d'),
    'x68': ('X68000.png', '8d0991499f7066e854d6a98a5a2db9efca616407bba1f4dd8de0a41b5c93333d'),
    'msx': ('MSX.png', 'a64a00e6079f07e956526626d8372d3094c53ba3e563f2db1be81b92193a2eb1'),
    'msx2': ('MSX2.png', 'eddd61317df066bdb56ddb3a5ffc7ea5138093425b065562e9eac0cbc4862c8b'),
    'msx2plus': ('MSX2+.png', '08282a3056ba88b02dde1dac70c9f98d50af1a9f97c0351e96084a5fabbabaf3'),
    'zxs': ('ZX-Spectrum.png', '1e2c2ef77a25f36a81e6bf7bcd6e6c9b5cdeb1ab5e37a26a0c56077321d68790'),
    'cpc': ('Amstrad-CPC.png', 'a4138129107a9644e528ad961ad73aa4003193f49c02e6f7f203c081ecbee5d0'),
    'scummvm': ('ScummVM.png', '6895f7e67ef9ba4a1cf9d3f9a5827b39b68a32156f4e84581c02f1d2d13746f0'),
}

_refused: set[str] = set()      # a file the server answered with another content: not asked again by this process


def forced() -> bool:
    """True when the player asked for the machine's icon on every game."""
    return load_preferences().get(PREFERENCE) is True


def cache_file(system_id: str):
    return data_directory() / 'BoxArt' / 'MachineIcons' / ICONS[system_id][0]


def _cached(system_id: str) -> bytes | None:
    try:
        with cache_file(system_id).open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == ICONS[system_id][1] else None


def _network_allowed() -> bool:
    return not running_tests()      # a test reaches the network only by replacing this


def _download(url: str) -> bytes:
    return cover_sources.request(url, MAX_BYTES)


def _fetch(system_id: str) -> None:
    name, digest = ICONS[system_id]
    try:
        data = _download(BASE_URL + urllib.parse.quote(name))
        if hashlib.sha256(data).hexdigest() != digest:
            _refused.add(system_id)
            return
        from .artwork import _atomic
        _atomic(cache_file(system_id), data)
    except (OSError, ValueError):
        pass        # offline, host down, a full disk: the fallback icon is used, and a later conversion asks again


def icon(system_id: str, online: bool = True) -> bytes | None:
    """The PNG of this machine's icon, from the cache or else fetched (when `online`); None when it cannot be had."""
    if system_id not in ICONS:
        return None
    data = _cached(system_id)
    if data is not None or not online or system_id in _refused or not _network_allowed():
        return data
    worker = threading.Thread(target=_fetch, args=(system_id,), daemon=True)
    worker.start()
    worker.join(WAIT_SECONDS)
    return _cached(system_id)
