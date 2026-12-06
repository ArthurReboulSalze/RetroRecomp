"""Adventure (ScummVM): adventure games run in ScummVM, one executable per game (docs/SCUMMVM.md).

A category of its own, emulated and 0 % native by design: nothing is recompiled, and nothing is meant to be. The input is a
game folder (or its ZIP, or its CD image); ScummVM's own detection names the game; the runtime is the build family of the detected engine
(scummvm_build); the game's files are packed, unchanged, into the executable (scummvm_export). No game is named here.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from . import OptionKey, SystemProfile
from .specs import Catalogues, Identify, ReportShape


def folder_may_hold_a_game(folder) -> bool:
    """Whether the file names directly in `folder` may be game data: the look `scummvm_export.find_game_folders` makes on each folder
    (one function for both, `_may_hold_a_game`), before the detection runtime is built or run."""
    import os
    from ..scummvm_export import _may_hold_a_game
    from .registry import rom_candidate_extensions
    try:
        with os.scandir(folder) as entries:
            names = [entry.name for entry in entries if entry.is_file()]
    except OSError:
        return False
    return _may_hold_a_game(names, rom_candidate_extensions())


class ScummvmProfile(SystemProfile):
    id = 'scummvm'
    netplay_seats = 1
    # Game.exe ends with the pack of the game's files, which ScummVM finds from the file's last 24 bytes (scummvm_export):
    # nothing may follow it, so no identity trailer (export_identity). Not a multiplayer machine either.
    identity_trailer = False
    # Every notice of its executables (retrorecomp/notices.py): the runtime is its own program, not the player shell.
    notice_files = ('licenses/scummvm.md', 'native/scummvm/LICENSE', 'licenses/freetype.md', 'licenses/SDL2.md', 'licenses/llvm-mingw.md',
                    'licenses/crt-lottes.md', 'licenses/audio-decoders.md')
    shell_notices = False
    standalone_player = True        # ScummVM's own player, no common player shell
    name = 'Adventure (ScummVM)'
    extensions = ()
    export_folder = 'ScummVM'
    video_modes = ('scummvm',)
    status = 'supported'     # the owner's decision of 7 November 2026; what that means here is written in docs/SCUMMVM.md
    scope_note = ('Emulated, 0 % native code, by design: ScummVM interprets the game. Ogg Vorbis, FLAC and MP3 are decoded '
                  '(CD audio rips, compressed speech); MPEG-2 video, Theora and AAC are not, and a game that needs one says so in its window.')
    emulated = 'ScummVM interprets the game; no CPU is recompiled and none will be: the native share is 0 by design.'
    accepts_folders = True
    media_kinds = ('folder',)
    title_from_romset = True
    linux = 'witnessed'   # one small game (Lure of the Temptress) from its packed exe on a Debian 13 PC, 6 November 2026 (docs/SCUMMVM.md)
    fallback_display = 'opcodes'
    option_keys = (OptionKey('scummvm_choice', kind='choice', label='scummvm_choice', hint='tip_scummvm_choice',
                             choices=tuple(range(0, 10)), default=0, changes_run=True),
                   OptionKey('scummvm_pack', signature=False, kind='action', label='scummvm_pack', hint='tip_scummvm_pack'))
    # A folder is claimed in the stage that looks at the input itself, before any other machine (a file is never this one's).
    identify = Identify(path_order=5)
    report_shape = ReportShape('scummvm_export', 'scummvm')
    # libretro-thumbnails/ScummVM (Named_Boxarts, Named_Titles, Named_Snaps) and ScreenScraper platform 123 ("ScummVM"),
    # both checked at their source on 6 November 2026.
    catalogues = Catalogues(libretro='libretro-thumbnails/ScummVM', screenscraper=123, thegamesdb=0, igdb='')

    def request_identity(self, item, options: dict, settings: dict) -> None:
        """A folder is never hashed as a file: unless the player chose a cover, the item gets the cover file the shared
        cover pipeline finds for the detected title (or the converter's own picture), which freshness then hashes in
        place of the input. The reviewed cover-reference lookup is skipped for game folders (docs/SCUMMVM.md)."""
        from ..scummvm_export import folder_cover, is_archive
        if item.cover or not options.get('use_cover', True) or not (Path(item.path).is_dir() or is_archive(item.path)):
            return
        if is_archive(item.path):       # the pictures beside a ZIP belong to its folder of archives, not to this game
            with tempfile.TemporaryDirectory() as nothing:
                item.cover = folder_cover(item.title, Path(nothing), online=options.get('online_cover', True),
                                          emit=lambda message: None)
            return
        item.cover = folder_cover(item.title, Path(item.path), online=options.get('online_cover', True),
                                  emit=lambda message: None)

    def identify_path(self, path: Path, suffix: str, selected_system: str | None):
        if Path(path).is_dir():
            if selected_system and selected_system != self.id:
                return None         # another console was chosen: no detection runtime is built for a folder that is not an adventure's
            return self if self.claims_folder(path) else None
        if suffix == '.zip' and self.claims_archive(Path(path)):
            return self
        if suffix in ('.iso', '.cue'):
            return self.identify_image(Path(path), selected_system)
        if suffix in ('.bin', '.img'):
            self.refuse_image_file(Path(path))
        return None

    def identify_image(self, path: Path, selected_system: str | None):
        """A PC CD image. The machines that have discs are asked first (claims_image); a disc that is nobody's is refused here,
        with the reason, since this machine was the last one able to read it."""
        from ..scummvm_export import disc_refusal
        from . import ConsoleMismatchError, UnsupportedConsoleError
        if not path.is_file():
            return None
        verdict = self.claims_image(path)
        if verdict is None:
            return None
        if not verdict:
            raise UnsupportedConsoleError(disc_refusal(path))
        if selected_system and selected_system != self.id:
            raise ConsoleMismatchError('Detected Adventure (ScummVM); choose Automatic or Adventure (ScummVM).', self.id)
        return self

    def claims_image(self, path: Path, started=None, notice=None):
        """True: an adventure's CD. False: looked into, no adventure. None: another machine's disc (or one it has something to
        say about), or no detection to look with; the others answer."""
        from ..core import ConversionError
        from ..scummvm_build import ScummvmBuildError
        from ..scummvm_export import ScummvmExportError, archive_games, archive_members
        from .registry import path_stage
        for other in path_stage():
            if other is self:
                continue
            try:
                if other.identify_path(path, path.suffix.casefold(), None) is not None:
                    return None
            except Exception:
                return None
        if archive_members(path) is None:
            return False
        try:
            return bool(archive_games(path, started))
        except ScummvmExportError as exc:
            raise ConversionError(str(exc)) from exc
        except ScummvmBuildError as exc:
            if notice:
                notice(exc.key)
            return None

    def refuse_image_file(self, path: Path) -> None:
        """The .bin or .img of an adventure's CUE sheet is not the disc: say which file to convert."""
        from ..psx import described_by_sheet
        from . import UnsupportedConsoleError
        sheet = described_by_sheet(path)
        if sheet is not None and sheet.suffix.casefold() == '.cue' and self.claims_image(sheet):
            raise UnsupportedConsoleError(f'{path.name} is a file of {sheet.name}: convert the sheet.')

    def claims_archive(self, path: Path, started=None, notice=None) -> bool:
        """A ZIP of a game folder. Every other machine that reads a ZIP itself (romsets, disks) is asked first, and a ZIP
        that cannot hold a game is never unpacked (scummvm_export.archive_members)."""
        from ..core import ConversionError
        from ..scummvm_build import ScummvmBuildError
        from ..scummvm_export import ScummvmExportError, archive_games, archive_members, mostly_one_dump
        from .registry import path_stage
        if archive_members(path) is None:
            return False
        for other in path_stage():
            if other is self:
                continue
            try:
                if other.identify_path(path, '.zip', None) is not None:
                    return False
            except Exception:       # that machine's own refusal: it is said again below if no game is found here
                pass
        try:
            return bool(archive_games(path, started))
        except ScummvmExportError as exc:               # a ZIP that cannot be unpacked: an error on that item
            if mostly_one_dump(path):
                return False
            raise ConversionError(str(exc)) from exc
        except ScummvmBuildError as exc:
            # No detection (tools missing, or its build failed): the ZIP keeps the answer the machines give it, since
            # nothing says it holds an adventure; the window's scan says once why it was not looked into.
            if notice and not mostly_one_dump(path):
                notice(exc.key)
            return False

    def slow_to_identify(self, path: Path) -> bool:
        """A file the window must not read on its own thread: a ZIP or CD image that may have to be unpacked."""
        from ..scummvm_export import archive_members, is_archive
        return is_archive(path) and archive_members(path) is not None

    def look_ahead(self, path: Path, notice) -> None:
        """The long part of identifying such a file, done by the scan so that it can say when the detection has to be built.
        Any failure is left for identification, which puts it on the item's row."""
        if self.slow_to_identify(path):
            from ..scummvm_export import is_disc_image
            claims = self.claims_image if is_disc_image(path) else self.claims_archive
            try:        # the same order as identification: a romset of another machine is not unpacked here either
                claims(Path(path), (lambda: notice('scummvm_preparing')) if notice else None, notice)
            except Exception:
                pass

    def files_set_aside(self, folder: Path) -> list[str]:
        from ..scummvm_export import cartridges_inside
        return cartridges_inside(folder)

    def unrecognised_note(self, folder: Path) -> str:
        """The interface sentence for a folder that gave no game although it holds more than ROMs; '' otherwise."""
        from ..scummvm_export import looks_like_game_data
        return 'adventure_not_recognised' if looks_like_game_data(folder) else ''

    def find_folders(self, root: Path, notice=None) -> list[Path]:
        """The game folders below `root`. Without the build tools (and no runtime built yet) detection cannot run: the
        discovery refuses with a sentence (FolderDiscoveryUnavailable) instead of starting a build. With them, `notice`
        receives the sentence that says a build of the detection is starting (minutes, on a first use)."""
        from ..scummvm_build import ScummvmBuildError
        from ..scummvm_export import find_game_folders
        from .registry import FolderDiscoveryUnavailable
        try:
            return find_game_folders(Path(root), (lambda: notice('scummvm_preparing')) if notice else None)
        except ScummvmBuildError as exc:        # no tools, no network, or a failed build: say which, never a dead scan
            raise FolderDiscoveryUnavailable(exc.key, str(exc)) from exc

    def run_option_action(self, name: str, step) -> str:
        """The button of an OptionKey of kind 'action', off the window's thread: `step(key, **values)` says what it is doing
        (interface string keys). Returns the key of the result; an exception's text is the failure. The only one: the pack."""
        from ..scummvm_build import prepare_pack

        def said(text: str) -> None:
            fetched = re.match(r'Téléchargement de (\S+?)(?:…| )', text)
            if fetched:
                step('tools_step_download', name=fetched.group(1))
            elif text.startswith('Mise à jour de SDL'):
                step('deps_step_sdl_update')
            elif 'SDL2' in text:
                step('deps_step_sdl')
            else:
                step('scummvm_pack_compile')
        return 'scummvm_pack_done' if prepare_pack(said) else 'scummvm_pack_ready'

    def claims_folder(self, folder: Path) -> bool:
        from ..core import ConversionError
        from ..scummvm_build import ScummvmBuildError
        from ..scummvm_export import candidates_of
        if not folder_may_hold_a_game(folder):
            return False            # the cheap look of find_game_folders first: console ROMs, archives and pictures start no detection
        try:
            return bool(candidates_of(Path(folder)))
        except ScummvmBuildError as exc:                   # tools missing, or the detection runtime failed to build
            raise ConversionError(str(exc)) from exc       # an error on that item, not a crash

    def read_rom(self, path: Path):
        from ..core import ConversionError
        from ..scummvm_build import ScummvmBuildError
        from ..scummvm_export import ScummvmExportError, read_folder
        from ..scummvm_export import is_archive
        if not Path(path).is_dir() and not is_archive(path):
            # The selection "Adventure (ScummVM)" hands every queued file here: a folder, its ZIP, or its CD image.
            raise ConversionError('An adventure game is a folder, its ZIP or its CD image (ISO, or CUE and BIN), not this '
                                  f'file: {Path(path).name}')
        try:
            return read_folder(Path(path))
        except (ScummvmBuildError, ScummvmExportError) as exc:    # an error on that item, never a crash of the scan
            raise ConversionError(str(exc)) from exc

    def default_video_mode(self, path: Path) -> str:
        return 'scummvm'

    def convert(self, path: Path, **options) -> Path:
        from ..scummvm_export import convert
        return convert(path, **options)


SCUMMVM = ScummvmProfile()
