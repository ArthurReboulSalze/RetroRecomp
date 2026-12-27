"""NES cartridge profile, kept separate from the Sega and Game Boy engines."""
from __future__ import annotations

from pathlib import Path

from . import Capabilities, Cpu, OptionKey, SimulationSource, SystemProfile
from .specs import (CARTRIDGE_BOUNDS, Catalogues, Identify, InputLayout, LibraryLayout, PathSpec, ReportShape,
                    SharedKnowledge)


class NesProfile(SystemProfile):
    id = "nes"
    netplay_session = True
    netplay_portable = True
    netplay_gun_pad = True               # the second pad is read beside a single gun (pointer_keeps_player2)
    # Two seats unless the conversion report says more: a game that reads the NES Four Score (players 3 and 4) reports
    # `input_players` 4 (lobby_check.players_in_report); an export without that field is never offered more than two.
    netplay_seats_ceiling = True
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py), below the build project.
    # The standard, the Zapper, the Four Score and the mapper are compile definitions of the project's CMake file, whose other
    # lines hold paths and the version.
    simulation_sources = (SimulationSource('cycle/native/generated/game_cyc*.c'),
                          SimulationSource('CMakeLists.txt', keep='RR_NES_(?:PAL|ZAPPER|FOUR_SCORE|STATIC_MAPPER)=\\d+'),)
    # The third-party components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/nesrecomp.md', 'licenses/emu2413.md')
    name = "Nintendo NES"
    extensions = (".nes",)
    archived_rom_limits = (('.nes', 128 * 1024 * 1024 + 528),)
    export_folder = "Nintendo NES"
    video_modes = ("ntsc", "pal")
    cpus = (Cpu("6502", "main", "cycles"),)
    quick_state_family = "nes"
    stamp_groups = ('conversion_gates', 'held_saves')
    capabilities = Capabilities(guns=("zapper",), battery=True)
    feedback_kinds = frozenset({3, 4})
    option_keys = (OptionKey("nes_advanced_scan"),)
    path_spec = PathSpec(order=3, sections=(("mos6502", "nes"),), source_bounds=(("rom", CARTRIDGE_BOUNDS),),
                         required_sources=("rom",),
                         shapes=(("mos6502", "nes", dict(roles=("rom",), caps={"nes_rows": 65536, "opcode_ptr": 65536},
                                                         unit=0x1000, pc_window=(0x8000, 0xffff),
                                                         windows=((0, 0x2000), (0x6000, 0x10000)), guard="first")),))
    report_shape = ReportShape("nes", "host_audio")
    catalogues = Catalogues(libretro="libretro-thumbnails/Nintendo_-_Nintendo_Entertainment_System",
                            screenscraper=3, thegamesdb=7, igdb="nes", wikidata=("Q172742",), cover_references=True)
    library_layout = LibraryLayout(folder="nes", summary_glob="*/*/cycle-seeds.trace", identity="grandfolder")
    input_layout = InputLayout(("a", "b"), (), "select", 180, script_format="nes", script_suffix=".input")
    shared_knowledge = SharedKnowledge("stable", site_builder=True)
    host_adapter = "adapters/rrhk_nes.c"
    scan_budget = 'nes'        # scan_levels.nes_budget
    # The iNES signature wins over every other header in a headerless dump.
    identify = Identify(content_order=1)

    def identify_content(self, data: bytes):
        return self if data.startswith(b"NES\x1a") else None

    def read_rom(self, path: Path):
        from ..nes import read_nes_rom
        return read_nes_rom(path)

    def default_video_mode(self, path: Path) -> str:
        value = self.read_rom(path).video_standard
        return 'ntsc' if value == 'multi' else value

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..nes_catalog import game_rows
        from ..request_rows import hold_read, hold_standard

        def rows_of(rom):
            hold_standard(settings, options, rom.video_standard)        # the file's name says it when the header does not
            return game_rows(rom.data, rom.path.name)
        hold_read(settings, lambda: self.read_rom(item.path), rows_of)

    def convert(self, path: Path, **options) -> Path:
        from ..nes import convert_nes
        return convert_nes(path, **options)


NES = NesProfile()
