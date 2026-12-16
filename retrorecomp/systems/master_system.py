"""Master System cartridge profile; PAL/NTSC defaults are SMS-specific."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from . import Capabilities, Cpu, find_profile, SimulationSource, SystemProfile
from ..z80_chain import SEGA_MAPPER
from .specs import (CARTRIDGE_BOUNDS, Catalogues, Identify, InputLayout, LibraryLayout, PathSpec, ReportShape,
                    SharedKnowledge)


def sega_profile(data: bytes, byte_size: int) -> SystemProfile | None:
    """The Master System or the Game Gear, from the region nibble of a 'TMR SEGA' header; None without one.
    The two share a cartridge format: a known header is stronger evidence than a misnamed extension. A reviewed dump
    (sega_dumps, when `data` is the whole file) has its console from the review, whatever its nibble says."""
    offset = 512 if byte_size % 16384 == 512 else 0
    sega = data[offset:]
    if len(data) == byte_size:
        from ..sega_dumps import console_of
        known = console_of(hashlib.sha256(sega).hexdigest())
        if known:
            return find_profile(known)
    for header in (0x7ff0, 0x3ff0, 0x1ff0):
        if sega[header:header + 8] == b'TMR SEGA' and len(sega) > header + 15:
            region = sega[header + 15] >> 4
            if region in (3, 4): return find_profile('sms')
            if region in (5, 6, 7): return find_profile('gg')
    return None


def refine_by_header(profile: SystemProfile, path: Path, data: bytes | None) -> SystemProfile:
    """An extension match of either Sega console, settled by the header also inside ZIPs."""
    if data is None and not path.is_file():
        return profile
    if data is None:
        byte_size = path.stat().st_size
        # The whole file when it is a cartridge's size (at most 4 MiB and a copier header), for the reviewed dumps' hash.
        with path.open('rb') as source:
            data = source.read(byte_size if byte_size <= 4 * 1024 * 1024 + 512 else 0x8000 + 512)
    else:
        byte_size = len(data)
    return sega_profile(data, byte_size) or profile


class MasterSystemProfile(SystemProfile):
    id = "sms"
    netplay_session = True
    netplay_portable = True
    netplay_gun_pad = True               # the second pad is read beside a single gun (pointer_keeps_player2)
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py), below the build project.
    # The translated Z80 code, the clocks of the video standard, the glue patched for it, the recompiler's
    # settings; of the file that embeds the ROM (known by its SHA-256) and the title, only the Light Phaser values.
    simulation_sources = (SimulationSource('generated/*.c'),
                          SimulationSource('generated/*.h'),
                          SimulationSource('runtime_glue.c'),
                          SimulationSource('sms_clocks.h'),
                          SimulationSource('game.toml'),
                          SimulationSource('embedded_rom.c', keep='const int sms_light_phaser\\w* = -?\\d+;'),)
    # The third-party components compiled into its games (retrorecomp/notices.py); the player shell's are added.
    notice_files = ('licenses/smsggrecomp.md', 'licenses/z80-recomp-core.md', 'licenses/superzazu-z80.md')
    name = "Master System"
    extensions = (".sms",)
    archived_rom_limits = (('.sms', 4 * 1024 * 1024 + 512),)
    export_folder = "Master System"
    video_modes = ("ntsc", "pal")
    cpus = (Cpu("z80", "main", "cycles"),)
    quick_state_family = "gamestate"
    capabilities = Capabilities(guns=("light_phaser",))
    feedback_kinds = frozenset({1})
    converter_publishes = True
    options_tab = "options_master_system"
    host_adapter = "adapters/rrhk_sms.c"
    scan_budget = 'sega'        # scan_levels.sega_budget
    # delivery_evidence (G5 and G8, retrorecomp/sega_evidence.py); the banked Z80 chain (retrorecomp/z80_chain.py, cpu.py)
    stamp_groups = ('conversion_gates', 'z80_main', 'hostkit_sprite_option')
    # What the banked Z80 chain reads instead of constants: the Sega mapper's slots, its RAM cut and its cycle table.
    z80_machine = SEGA_MAPPER
    # The Z80 map of the Master System and the Game Gear is declared once, here (the Game Gear lists the section).
    path_spec = PathSpec(order=0, sections=(("z80", "sms"),), source_bounds=(("rom", CARTRIDGE_BOUNDS),),
                         required_sources=("rom",),
                         shapes=(("z80", "sms", dict(roles=("rom",), caps={"sega5": 65536, "window4": 4096},
                                                     pc_below=0xbf01)),))
    report_shape = ReportShape("core", "strict_checks")
    catalogues = Catalogues(libretro="libretro-thumbnails/Sega_-_Master_System_-_Mark_III", screenscraper=2,
                            thegamesdb=35, igdb="sms", wikidata=("Q209868",), cover_references=True)
    # The library of the Master System predates the per-console folders.
    library_layout = LibraryLayout(folder="", summary_glob="*/compilation.json", companion="observations.log")
    input_layout = InputLayout(("a", "b"), (), None, 240, start=False, script_format="sega")
    shared_knowledge = SharedKnowledge("stable", site_builder=True)
    # Also asked for the bytes of a headerless dump: the Game Gear is told apart by the same header.
    identify = Identify(content_order=3)

    def refine_match(self, path: Path, data: bytes | None):
        return refine_by_header(self, path, data)

    def identify_content(self, data: bytes):
        return sega_profile(data, len(data))

    def read_rom(self, path: Path):
        from ..core import read_rom
        return read_rom(path)

    def default_video_mode(self, path: Path) -> str:
        # Dump headers identify export markets, not the host console clock.
        groups = re.findall(r"\(([^()]*)\)|\[([^\[\]]*)\]", path.stem)
        markets = {word.casefold() for pair in groups for group in pair
                   for word in re.split(r"\W+", group) if word}
        return "pal" if "europe" in markets and not markets.intersection(
            {"usa", "world", "japan"}) else "ntsc"

    def request_identity(self, item, options: dict, settings: dict) -> None:
        from ..peripherals import light_phaser_rows
        from ..request_rows import hold_read, hold_standard
        hold_read(settings, lambda: self.read_rom(item.path), light_phaser_rows)
        hold_standard(settings, options, self.default_video_mode(Path(item.path)))

    def convert(self, path: Path, **options) -> Path:
        return convert_checked(self, path, **options)


# The banked backend refuses an executable whose run differs from the
# reference CPU. The functions backend compared the same runs but only
# reported a divergence; it now meets the same gate before publication.
REFERENCE_CHECKS = ('reference_vdp_trace_match', 'reference_final_vdp_match',
                    'reference_final_ram_match', 'reference_final_png_match')


def _describe_devices(system, path: Path, destination: Path) -> None:
    """Add the devices and the instruction counts to the report the conversion wrote (gate G2, `sega_evidence.enrich_report`)."""
    from ..sega_evidence import enrich_report
    report = destination / 'conversion-report.json'
    if report.is_file():
        enrich_report(report, system.id, system.read_rom(path).data)


def convert_checked(system, path: Path, **options) -> Path:
    """Master System / Game Gear conversion. With the functions backend,
    imported hints from other players are not used (its function entries are
    matched by address, so a wrong-bank entry could replace real code off the
    tested routes), and a divergence from the reference fails the conversion:
    the previous export stays, as with banked."""
    from ..core import ConversionError, convert, executable_name
    from ..machine_cores import BANKED_MODE, FUNCTIONS_MODE
    if options.get('backend', BANKED_MODE) != FUNCTIONS_MODE or options.get('output') is None:
        result = convert(path, **options)
        _describe_devices(system, path, Path(options['output']) if options.get('output') else Path(result).parent)
        return result
    from .. import knowledge
    from ..publishing import publish_executable
    identity = (system.id, system.read_rom(path).sha256)
    publish = options.pop('publish_result', True)
    # The batch's retry may already set this cartridge aside: leaving a
    # nested set-aside would end the batch's own while it still converts.
    with knowledge._SET_ASIDE_LOCK:
        already = identity in knowledge._SET_ASIDE
    if already:
        executable = convert(path, publish_result=False, **options)
    else:
        with knowledge.imported_set_aside(*identity):
            executable = convert(path, publish_result=False, **options)
    destination = Path(options['output']).resolve()
    _describe_devices(system, path, destination)
    report = json.loads((destination / 'conversion-report.json').read_text(encoding='utf-8'))
    differences = [name[len('reference_'):] for name in REFERENCE_CHECKS if report.get(name) is not True]
    if differences:
        raise ConversionError(f"Native validation failed (functions backend): {', '.join(differences)} "
                              f'differ from the reference CPU. Previous export preserved; the Extended '
                              f'(banked) backend validates these checks. Details: {destination / "validation"}')
    if not publish:
        return executable
    title = options.get('title') or re.sub(r"\s*\([^)]*\)", "", Path(path).stem).strip()
    final = destination / executable_name(title)
    emit = options.get('emit', print)
    if publish_executable(executable, final, compact=True, emit=emit):
        emit(f"Nouvelle version prête ; remplacement à la fermeture du jeu : {final}")
    else:
        emit(f"Exécutable créé : {final}")
    return final


MASTER_SYSTEM = MasterSystemProfile()
