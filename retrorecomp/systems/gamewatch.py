"""LCD handhelds (Game & Watch): the player's own .mgw simulations, each in a window of its console's shape (docs/GAME_AND_WATCH.md).

Emulated and 0 % native by nature, beside Adventure (ScummVM): a .mgw holds no program of the console, only a simulation of it written in Lua, which
the engine (gw-libretro, zlib licence) interprets. In development: offered in no installation until the owner opens it (`available`).
"""
from __future__ import annotations

import os
from pathlib import Path

from . import SystemProfile
from .specs import Catalogues, Identify, ReportShape


class GamewatchProfile(SystemProfile):
    id = 'gnw'
    netplay_seats = 1
    name = 'LCD handhelds (Game & Watch)'
    extensions = ('.mgw',)
    export_folder = 'LCD handhelds'
    video_modes = ('lcd',)
    status = 'experimental'
    developer_only = True
    linux = 'witnessed'     # converted and played by scripts in WSL Debian 13, its window on a screen nobody sees, 1 January 2027; no real desktop yet (docs/GAME_AND_WATCH.md)
    scope_note = ('Emulated, 0 % native code, by nature: a .mgw file is a simulation of the console written in Lua, not its program. '
                  'One console per window, drawn whole; no quick states. On Linux the window was tried on hidden screens only.')
    emulated = 'A .mgw file is a simulation of the console, interpreted; it holds no program of the console, so nothing can be recompiled.'
    fallback_display = 'opcodes'
    records_play = False                # nothing is learned from a play
    # Its own player, not the common shell (native/gamewatch_player); it takes the shell's menu letters and icons.
    standalone_player = True
    shell_notices = False
    bundle_home = False
    # misc-fixed: the menu's letters; UPX: the delivered file is compressed.
    notice_files = ('licenses/gw-libretro.md', 'licenses/misc-fixed.md', 'licenses/SDL2.md', 'licenses/llvm-mingw.md', 'licenses/UPX.md')
    stamp_groups = ('conversion_gates',)          # the packed file's replay (delivery_evidence)
    identify = Identify(path_order=63)
    report_shape = ReportShape('gamewatch_conversion', 'gamewatch')
    # Each read at its source on 1 January 2027: libretro's folder (59 box pictures, named as the files in circulation are), ScreenScraper 52 (« Game & Watch »),
    # TheGamesDB 4950 (« Game & Watch »; its 4951, « Handheld Electronic Games (LCD) », is the other makers'). IGDB's page refuses programs:
    # its address (/platforms/g-and-w) is in the Web Archive (6 December 2026), its title was read in a search engine's answer.
    catalogues = Catalogues(libretro='libretro-thumbnails/Handheld_Electronic_Game', screenscraper=52, thegamesdb=4950, igdb='g-and-w')

    @property
    def archived_rom_limits(self):
        """Nothing while the machine is closed: the shared reader of ZIPs asks every registered machine, and a .mgw beside a cartridge would make it refuse
        the cartridge."""
        return (('.mgw', 16 * 1024 * 1024),) if self.available() else ()        # gamewatch_rom.MAX_FILE

    def available(self) -> bool:
        return os.environ.get('RETRO_RECOMP_GAMEWATCH') == '1'          # for development only (docs/GAME_AND_WATCH.md)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        from . import ConsoleMismatchError, UnsupportedConsoleError
        if suffix == '.zip' and self.available():
            # The shared reader knows the listed machines only, and this one is not listed while it is in development.
            from . import archive_rom
            try:
                suffix = archive_rom(path)[0]
            except ValueError:
                return None
        if suffix != '.mgw':
            return None
        if not self.available():
            raise UnsupportedConsoleError(f'{path.name}: LCD handhelds are in development and offered in no installation yet.')
        if selected_system not in (None, self.id):
            raise ConsoleMismatchError('Choose Automatic or LCD handhelds.', self.id)
        return self

    def request_identity(self, item, options: dict, settings: dict) -> None:
        """The start script this game gets is part of its request: a row added to the table converts that game alone again."""
        from ..gamewatch_rom import read_simulation
        from ..gamewatch_start import start_of
        try:
            settings['gamewatch_start'] = start_of(read_simulation(Path(item.path)).script_sha256).identity() or 'own'
        except (OSError, ValueError):
            settings['gamewatch_start'] = 'unreadable'

    def read_rom(self, path: Path):
        from ..core import ConversionError
        from ..gamewatch_rom import read_simulation
        try:
            return read_simulation(path)
        except ValueError as error:
            raise ConversionError(str(error)) from None

    def cover_titles(self, path: Path) -> tuple[str, ...]:
        # libretro files the boxes under the names of the files in circulation, but for « Time and Fun », « Time & Fun » there.
        if path.stem.casefold().startswith('dungeons and dragons'):
            return ('Dungeons & Dragons Computer Fantasy Game',)          # Mattel's own name for it, and libretro's
        return (path.stem.replace(' and ', ' & '),) if ' and ' in path.stem else ()

    def default_video_mode(self, path: Path) -> str:
        return 'lcd'

    def convert(self, path: Path, **options) -> Path:
        from ..gamewatch_conversion import convert
        return convert(path, **options)


GAMEWATCH = GamewatchProfile()
