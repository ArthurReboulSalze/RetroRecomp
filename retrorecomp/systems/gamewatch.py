"""LCD handhelds (Game & Watch): the player's own .mgw simulations, each in a window of its console's shape (docs/GAME_AND_WATCH.md).

Emulated and 0 % native by nature, beside Adventure (ScummVM): a .mgw holds no program of the console, only a simulation of it written in Lua, which
the engine (gw-libretro, zlib licence) interprets. Open to players from 1.21, on the owner's word.
"""
from __future__ import annotations

from pathlib import Path

from . import SystemProfile
from .specs import Catalogues, ReportShape


class GamewatchProfile(SystemProfile):
    id = 'gnw'
    netplay_seats = 1
    name = 'LCD handhelds (Game & Watch)'
    extensions = ('.mgw',)
    archived_rom_limits = (('.mgw', 16 * 1024 * 1024),)         # gamewatch_rom.MAX_FILE
    export_folder = 'LCD handhelds'
    video_modes = ('lcd',)
    status = 'supported'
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
    report_shape = ReportShape('gamewatch_conversion', 'gamewatch')
    # Each read at its source on 1 January 2027: libretro's folder (59 box pictures, named as the files in circulation are), ScreenScraper 52 (« Game & Watch »),
    # TheGamesDB 4950 (« Game & Watch »; its 4951, « Handheld Electronic Games (LCD) », is the other makers'). IGDB's page refuses programs:
    # its address (/platforms/g-and-w) is in the Web Archive (6 December 2026), its title was read in a search engine's answer.
    catalogues = Catalogues(libretro='libretro-thumbnails/Handheld_Electronic_Game', screenscraper=52, thegamesdb=4950, igdb='g-and-w')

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

    phone_contract = 2                  # the apps before 1.22 draw their pad over the console

    def phone_files(self, game, folder: Path) -> None:
        from ..gamewatch_phone import console_picture
        console_picture(Path(game.executable), folder)

    def convert(self, path: Path, **options) -> Path:
        from ..gamewatch_conversion import convert
        return convert(path, **options)


GAMEWATCH = GamewatchProfile()
