"""Original monochrome Game Boy cartridge profile."""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, OptionKey, SimulationSource, SystemProfile
from .specs import (CARTRIDGE_BOUNDS, Catalogues, Identify, InputLayout, LibraryLayout, PathSpec, ReportShape,
                    SharedKnowledge)


class GameBoyProfile(SystemProfile):
    id = "gb"
    netplay_seats = 1
    netplay_shared_only = True
    netplay_link_seats = 2        # the link cable: two consoles, proven 2 seats on one PC (Tetris, Dr. Mario) on 20 Nov 2026
    netplay_session = True
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py), below the build project.
    # game_main.c pins the model; its two lines that name the save folder carry the title.
    simulation_sources = (SimulationSource('game.c'),
                          SimulationSource('game.h'),
                          SimulationSource('game_internal.h'),
                          SimulationSource('game_funcs_*.c'),
                          SimulationSource('game_dispatch_chunk_*.c'),
                          SimulationSource('game_main.c', drop=('datas/games/', 'gb_context_set_save_id')),)
    # The third-party components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/gb-recompiled.md', 'licenses/dear-imgui.md')
    name = "Game Boy"
    extensions = (".gb",)
    archived_rom_limits = (('.gb', 8 * 1024 * 1024),)
    export_folder = "Game Boy"
    video_modes = ("dmg",)
    cpus = (Cpu("sm83", "main", "cycles"),)
    quick_state_family = "gb"
    host_adapter = "adapters/rrhk_gb.inc"
    scan_budget = 'gameboy'        # scan_levels.gameboy_budget
    capabilities = Capabilities(battery=True)
    stamp_groups = ('conversion_gates', 'gameboy', 'held_saves')
    feedback_kinds = frozenset({2})
    option_keys = (OptionKey("gb_deep_validation", label="gb_deep_validation", hint="tip_gb_deep_validation",
                             default=True),
                   OptionKey("gb_parallel_games", signature=False, kind="count", default=1))
    parallel_games_option = "gb_parallel_games"
    options_tab = "options_game_boy"
    path_spec = PathSpec(order=2, sections=(("sm83", "gb"),), source_bounds=(("rom", CARTRIDGE_BOUNDS),),
                         required_sources=("rom",),
                         shapes=(("sm83", "gb", dict(roles=("rom",), caps={"gb_offsets": 65536, "gb_rows": 65536},
                                                     unit=0x4000, pc_window=(0, 0x7fff))),))
    report_shape = ReportShape("gameboy", "generated_build")
    catalogues = Catalogues(libretro="libretro-thumbnails/Nintendo_-_Game_Boy", screenscraper=9, thegamesdb=4, igdb="gb",
                            wikidata=("Q186437",), cover_references=True)
    library_layout = LibraryLayout(folder="gb", summary_glob="*/trace.json", companion="entries.trace")
    input_layout = InputLayout(("a", "b"), (), "select", 180, script_format="gameboy")
    shared_knowledge = SharedKnowledge("stable", site_builder=True)
    # A headerless dump is a Game Boy cartridge when its header checksum, declared size and title agree (and it is not Color-only).
    identify = Identify(content_order=5)

    @staticmethod
    def header_matches(data: bytes) -> bool:
        """True when the header of a Game Boy or Game Boy Color cartridge checks out: checksum, declared size, title."""
        if len(data) >= 0x8000 and len(data) % 0x4000 == 0:
            checksum = 0
            for value in data[0x134:0x14d]:
                checksum = (checksum - value - 1) & 0xff
            title = data[0x134:0x143].split(b'\0', 1)[0]
            size_code = data[0x148]
            declared_size = (0x8000 << size_code) if size_code <= 8 else {
                0x52: 72 * 0x4000, 0x53: 80 * 0x4000,
                0x54: 96 * 0x4000}.get(size_code)
            return bool(checksum == data[0x14d] and declared_size == len(data)
                        and title and all(32 <= value < 127 for value in title))
        return False

    def identify_content(self, data: bytes):
        if self.header_matches(data) and data[0x143] != 0xC0:
            return self
        return None

    def refine_match(self, path: Path, data: bytes | None):
        """A cartridge whose header says Color-only is the Game Boy Color's, whatever its extension (a ``.gb`` or a ZIP holding one)."""
        if data is None and path.suffix.casefold() == '.gb':
            try:
                with path.open('rb') as source:
                    data = source.read(0x150)
            except OSError:
                return self
        if data is not None and len(data) >= 0x150 and data[0x143] == 0xC0:
            from .game_boy_color import GAME_BOY_COLOR
            return GAME_BOY_COLOR
        return self

    def read_rom(self, path: Path):
        from ..gameboy import read_game_boy_rom
        return read_game_boy_rom(path)

    def default_video_mode(self, path: Path) -> str:
        return "dmg"

    def convert(self, path: Path, **options) -> Path:
        from ..gameboy import convert_game_boy
        return convert_game_boy(path, **options)


GAME_BOY = GameBoyProfile()
