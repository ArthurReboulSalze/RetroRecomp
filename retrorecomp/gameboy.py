"""Game Boy (DMG) and Game Boy Color (CGB) conversion using one pinned SM83 static recompiler."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import time
import zlib
from typing import Callable

from . import __version__, timings, core_budget
from .conversion_common import (check_run_budget, convert_single, export_identity_marker, prepare_game_icon,
                                resolve_scan_level)
from .core import ConversionError, dependencies, executable_name, run, serialized_setup, slug
from .gameboy_runtime import adapt_generated_project
from .gameboy_pgo import install_profile
from .gameboy_build import preserve_unchanged_sources, share_native_bodies, compact_generated_dispatch
from .gameboy_boundary import adapt_bank_boundaries
from .gameboy_cartridge import cartridge_memory, cartridge_record, device_entries
from .gameboy_delivery import liveness_record, replay_delivered, require_moving_main_route, state_checks
from .gameboy_coverage import (ProbeScenario, TRACE_LIMIT, branch_entries, cpu_validation_scenarios, scenario_frames, FULL_VALIDATION_LEVELS,
                               probe_scenarios, read_entries, write_entries, entries_text)
from .library import atomic_json, atomic_text, entry_lock, file_sha256, library_root
from .report_schema import write_report
from .knowledge import bundled_record, record_for, schema3_module
from .metadata import write_game_metadata
from .paths import ROOT, ASSETS, data_directory, games_root, boxart_cache_directory
from .systems import archive_rom
from .platforms import build_executable, cmake_target_args, build_jobs, target_id, available_cpus
from .toolchain import describe as toolchain_description


ENGINE_URL = "https://github.com/arcanite24/gb-recompiled.git"
ENGINE_REV = "9150f87d82fa98abcb6ea22329170463f9702eb8"
MAX_ROM_BYTES = 8 * 1024 * 1024
SUMMARY = re.compile(r"\[INTERP\] Summary: fallbacks=(\d+) interpreter_entries=(\d+) "
                     r"interpreter_instructions=(\d+) interpreter_cycles=(\d+)")
INVENTORY = re.compile(r"\[INTERP\] Fallback inventory: sites=(\d+) dropped=(\d+) complete=(yes|no)")
CPU_MATCH = re.compile(r"\[DIFF\] Matched generated and interpreter execution for (\d+) steps / (\d+) frames")
RAM_STEPS = re.compile(r"\[RR-RAM\] ram_stub_instructions=(\d+) ram_stub_cycles=(\d+) "
                      r"ram_single_step_instructions=(\d+) ram_single_step_cycles=(\d+) "
                      r"highmem_stub_instructions=(\d+) highmem_stub_cycles=(\d+)")
HELPER_KINDS = ("store", "copy", "dma_page", "interrupt_dma")
HELPERS = re.compile(r"\[RR-HELPERS\] " + " ".join(rf"{kind}_entries=(\d+) {kind}_cycles=(\d+)" for kind in HELPER_KINDS))
FALLBACK_SITE = re.compile(r"\[INTERP\] Fallback site #\d+ ([0-9A-Fa-f]+):([0-9A-Fa-f]+) "
                          r"reason=(\w+) entries=(\d+) instructions=(\d+) cycles=(\d+)")


@dataclass(frozen=True)
class GameBoyVariant:
    """What differs between the two machines of the one engine (the Game Gear is to the Master System what the Color is to the Game Boy): the id
    that keys the library, the feedback and the host kit, the model the runtime is told, and the cartridge files each one reads. The original
    Game Boy is the default everywhere, so its conversion is what it was."""
    system_id: str
    name: str
    model: str                      # the runtime's `--model` default: "dmg" or "cgb"
    suffixes: tuple                 # the file names a cartridge or its single-ROM ZIP may have
    box_art: str                    # the folder of the box-art repository below BoxArt/
    requires_color_flag: bool = True    # the Color refuses a cartridge without the header's Color flag; only the test-ROM harness
                                        # (tools/gameboy_testroms.py --model cgb) lifts it, to run the public tests in the Color build


DMG = GameBoyVariant("gb", "Game Boy", "dmg", (".gb", ".bin", ".rom"), "Game Boy")
COLOR = GameBoyVariant("gbc", "Game Boy Color", "cgb", (".gbc", ".gb", ".bin", ".rom"), "Game Boy Color")


@dataclass(frozen=True)
class GameBoyRom:
    path: Path
    data: bytes
    crc32: int
    sha256: str
    header_title: str
    cgb_flag: int
    system_id: str = "gb"

    def metadata(self) -> dict:
        return {"name": self.path.name, "bytes": len(self.data),
                "crc32": f"{self.crc32:08X}", "sha256": self.sha256,
                "header_title": self.header_title, "cgb_flag": f"{self.cgb_flag:02X}",
                "system_id": self.system_id}


def read_game_boy_rom(path: Path, variant: GameBoyVariant = DMG) -> GameBoyRom:
    path = path.resolve()
    if path.suffix.casefold() == ".zip":
        suffix, data = archive_rom(path)
        if suffix not in variant.suffixes:
            if variant is DMG:
                raise ConversionError("This ZIP does not contain a Game Boy .gb cartridge.")
            raise ConversionError(f"This ZIP does not contain a {variant.name} {variant.suffixes[0]} cartridge.")
    elif path.suffix.casefold() in variant.suffixes:
        with path.open("rb") as source:
            data = source.read(MAX_ROM_BYTES + 1)
    else:
        if variant is DMG:
            raise ConversionError("Choose a Game Boy .gb cartridge or single-ROM ZIP.")
        raise ConversionError(f"Choose a {variant.name} {variant.suffixes[0]} cartridge or single-ROM ZIP.")
    if not 0x8000 <= len(data) <= MAX_ROM_BYTES or len(data) % 0x4000:
        raise ConversionError(f"Invalid {variant.name} cartridge size (expected 32 KiB to 8 MiB in 16 KiB banks).")
    cgb_flag = data[0x143]
    if variant is DMG and cgb_flag == 0xC0:
        raise ConversionError("This cartridge requires Game Boy Color; the current profile targets original Game Boy.")
    if variant.model == "cgb" and variant.requires_color_flag and not cgb_flag & 0x80:
        raise ConversionError("This cartridge is for the original Game Boy (its header has no Color flag); convert it with the Game Boy profile.")
    title = data[0x134:0x143].split(b"\0", 1)[0].decode("ascii", errors="replace").strip()
    return GameBoyRom(path, data, zlib.crc32(data), hashlib.sha256(data).hexdigest(), title, cgb_flag, variant.system_id)


@serialized_setup
def _dependencies(emit: Callable[[str], None]) -> tuple[Path, Path, Path, Path, str]:
    from .platforms import require_backend
    require_backend('gb')
    # Reuse the already-pinned SDL2 static build. The Game Boy compiler and
    # runtime remain separate from the Master System/ Game Gear CPU backend.
    _, sdl, cmake, generator = dependencies(emit)
    engine = ROOT / ".deps/gb-recompiled"
    if not engine.exists():
        emit("Downloading pinned Game Boy recompiler…")
        run(["git", "clone", ENGINE_URL, engine], timeout=600)
    current = run(["git", "-C", engine, "rev-parse", "HEAD"]).strip()
    if run(["git", "-C", engine, "status", "--porcelain"]).strip():
        raise ConversionError("The cached Game Boy compiler has local changes; refusing to use or replace them.")
    if current != ENGINE_REV:
        run(["git", "-C", engine, "fetch", "--depth", "1", "origin", ENGINE_REV], timeout=600)
        run(["git", "-C", engine, "checkout", "--detach", ENGINE_REV])
    if run(["git", "-C", engine, "rev-parse", "HEAD"]).strip() != ENGINE_REV:
        raise ConversionError("Unexpected Game Boy compiler revision.")
    build = engine / ('build-retrorecomp' if os.name == 'nt' else 'build-retrorecomp-' + target_id())
    compiler = build_executable(build / 'bin', 'gbrecomp')
    stamp = build / "retro-recomp-revision.txt"
    if not compiler.is_file() or not stamp.is_file() or stamp.read_text(encoding="ascii").strip() != ENGINE_REV:
        emit("Building the pinned Game Boy recompiler…")
        run([cmake, "-S", engine, "-B", build, "-G", generator, *cmake_target_args(),
             f"-DCMAKE_PREFIX_PATH={sdl.as_posix()}", "-DBUILD_TESTS=OFF"], timeout=600)
        run([cmake, "--build", build, "--config", "Release", "--target", "gbrecomp", "--parallel", build_jobs()],
            timeout=1800)
        if not compiler.is_file():
            raise ConversionError("Game Boy recompiler build produced no executable.")
        stamp.write_text(ENGINE_REV + "\n", encoding="ascii")
    return engine, compiler, sdl, cmake, generator


def _probe(executable: Path, build: Path, frames: int, trace: Path,
           scenario: ProbeScenario = ProbeScenario('boot'), frame_trace: Path | None = None) -> dict:
    # A game with battery RAM writes its save beside the executable when it ends: the next probe of the same folder would start
    # from it. Every probe starts from an empty data folder (the probes of one conversion run one after the other).
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    trace.unlink(missing_ok=True)
    command = [executable, "--headless", "--limit-frames", str(frames),
               "--report-interpreter-hotspots", "--trace-entries", trace]
    if frame_trace is not None:
        frame_trace.unlink(missing_ok=True)
        command += ['--frame-trace', frame_trace]
    if scenario.input_script:
        command += ['--input', scenario.input_script]
    output = run(command,
                 cwd=build, log=build / "validation.log", timeout=600)
    if f'[LIMIT] Reached frame limit {frames}' not in output:
        raise ConversionError('Game Boy probe ended before the requested frame limit.')
    inventory = INVENTORY.search(output)
    if not inventory or inventory.group(3) != "yes":
        raise ConversionError("Game Boy fallback inventory is missing or incomplete.")
    match = SUMMARY.search(output)
    if match:
        fallback, entries, instructions, cycles = map(int, match.groups())
    elif "[INTERP] No interpreter fallback recorded." in output:
        fallback = entries = instructions = cycles = 0
    else:
        raise ConversionError("Game Boy interpreter use could not be measured.")
    steps = RAM_STEPS.search(output)
    if not steps:
        raise ConversionError("Game Boy writable-code instruction counts could not be measured.")
    (stub_instructions, stub_cycles, single_instructions, single_cycles,
     highmem_instructions, highmem_cycles) = map(int, steps.groups())
    helpers = HELPERS.search(output)
    if not helpers:
        raise ConversionError("Game Boy guarded-helper counts could not be measured.")
    helper_counts = list(map(int, helpers.groups()))
    sites = [{"bank": int(bank, 16), "address": address.upper(), "reason": reason,
              "entries": int(count), "instructions": int(ops), "cycles": int(ticks)}
             for bank, address, reason, count, ops, ticks in FALLBACK_SITE.findall(output)]
    return {"scenario": scenario.name, "input_script": scenario.input_script,
            "frames": frames, "interpreter_handoffs": fallback,
            "interpreter_entries": entries, "interpreter_instructions": instructions,
            # Code run one instruction at a time by the generated dispatch (upstream RAM stub; Retro-Recomp's
            # single-instruction executor; upstream stub for 0xFF00-0xFF7F): not native code, not an interpreter
            # session, counted apart from both. Instructions the pinned interpreter runs through the same stubs
            # inside a session are in the interpreter figures. The upstream HRAM stub (signature-matched OAM-DMA
            # wait routine, a guarded helper) is not counted.
            "ram_stub_instructions": stub_instructions, "ram_stub_cycles": stub_cycles,
            "ram_single_step_instructions": single_instructions, "ram_single_step_cycles": single_cycles,
            "highmem_stub_instructions": highmem_instructions, "highmem_stub_cycles": highmem_cycles,
            # Gate G3: the guarded helpers (native bodies that take over a recognised routine of writable code after checking its
            # live bytes) are counted too: how many times each kind was entered, and the guest cycles of those entries. They are
            # neither interpreter sessions nor instructions run one at a time, and they are not hidden in the native figure.
            "guarded_helpers": {kind: {"entries": helper_counts[2 * index], "cycles": helper_counts[2 * index + 1]}
                                for index, kind in enumerate(HELPER_KINDS)},
            "interpreter_cycles": cycles, "interpreter_percent": None,
            "fallback_sites": int(inventory.group(1)), "fallback_sites_dropped": int(inventory.group(2)),
            "fallback_details": sites,
            "trace_entries_bytes": trace.stat().st_size if trace.is_file() else 0,
            # Gate G8: what the picture, the sound, the RAM and the program counter did over the frames of the probe
            # (delivery_evidence.liveness_summary); None when the probe was run without the per-frame trace.
            "liveness": liveness_record(frame_trace) if frame_trace is not None and frame_trace.is_file() else None}


def _cpu_compare(executable: Path, build: Path, frames: int,
                 scenario: ProbeScenario = ProbeScenario('boot'), tag: str = '') -> str:
    command = [executable, "--differential", "--differential-frames", str(frames)]
    if scenario.input_script:
        command += ['--input', scenario.input_script]
    output = run(command,
                 cwd=build, log=build / f"validation-cpu-{scenario.name}{'-' + tag if tag else ''}.log", timeout=600)
    match = CPU_MATCH.search(output)
    if not match or int(match.group(2)) != frames:
        raise ConversionError("Game Boy CPU comparison did not report a completed match.")
    return match.group(0)


def _gb_parallelism(parallel_games: int) -> tuple[int, int]:
    """Bound compiler processes and independent CPU checks during batch work: the share of the conversions running now
    (core_budget), else of `parallel_games`."""
    per_game = core_budget.share() if core_budget.counted() else max(1, available_cpus() // parallel_games)
    return min(int(build_jobs()), per_game), 3 if per_game >= 6 else 2 if per_game >= 4 else 1


def _verified_trace(rom: GameBoyRom) -> Path | None:
    folder = library_root(rom.system_id) / rom.sha256
    try:
        record = json.loads((folder / 'trace.json').read_text(encoding="utf-8"))
        return _trace_from_record(folder, record, rom.sha256)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def _trace_from_record(folder: Path, record: dict, identity: str) -> Path | None:
    if record.get('rom_sha256') != identity or record.get('engine_revision') != ENGINE_REV:
        return None
    # A stop between trace replacement and manifest commit must not discard
    # the last verified library. The backup is bounded and only kept until
    # the new pair is committed; it is never trusted without its old checksum.
    for name in ('entries.trace', 'entries.trace.previous'):
        path = folder / name
        try:
            if (path.stat().st_size <= TRACE_LIMIT and
                    file_sha256(path) == record.get('trace_sha256')):
                return path
        except OSError:
            pass
    return None


def _remember_trace(rom: GameBoyRom, trace: Path) -> None:
    incoming = read_entries(trace, len(rom.data))
    if not incoming:
        return
    folder = library_root(rom.system_id) / rom.sha256
    with entry_lock(folder):
        verified = _verified_trace(rom)
        previous = read_entries(verified, len(rom.data))
        entries = previous | incoming
        if entries == previous:
            return
        target = folder / "entries.trace"
        backup = folder / 'entries.trace.previous'
        if verified is not None and verified != backup:
            # Preserve exact old line endings for existing Windows checksums.
            with verified.open(encoding='ascii', newline='') as stream:
                atomic_text(backup, stream.read())
        atomic_text(target, entries_text(entries))
        atomic_json(folder / "trace.json", {"rom_sha256": rom.sha256,
            "title": rom.path.stem,
            "engine_revision": ENGINE_REV,
            "trace_sha256": file_sha256(target),
            "entry_count": len(entries), "kind": "headless_observed_entries"})
        try:
            backup.unlink(missing_ok=True)
        except OSError:
            pass  # A reader can still hold it on Windows; next write retries.


def _gameplay_entries(rom: GameBoyRom) -> set[tuple[int, int]]:
    """The entries this player's own play recorded for the exact cartridge (feedback records of the cartridge's machine)."""
    from .feedback import records
    entries = set()
    for row in records(getattr(rom, 'system_id', 'gb'), rom.sha256, 2, rom):
        pc, bank = row.address, row.auxiliary
        offset = bank*0x4000 + (pc & 0x3fff)
        span = min(len(row.data), 0x4000 - (pc & 0x3fff))
        if (pc < 0x8000 and bank < len(rom.data)//0x4000 and
                row.data and rom.data[offset:offset+span] == row.data[:span]):
            entries.add((bank, pc))
    return entries


def _bank_entries(rom: GameBoyRom, *, imported: bool = True) -> set[tuple[int, int]]:
    """The shared entries of a machine whose records are schema 3 documents (the Game Boy Color, `gbc_knowledge`); none for the
    original Game Boy, whose banks are read as schema 1 records."""
    module = schema3_module(getattr(rom, 'system_id', 'gb'))
    return module.shared_entries(rom.sha256, len(rom.data), imported=imported) if module else set()


def _known_entries(rom: GameBoyRom, *, imported: bool = True) -> set[tuple[int, int]]:
    """Entries a conversion starts from. Without `imported`, only this player's
    library and gameplay rows and the qualified bank: hints from other
    players guide a conversion but are remembered only once it observes them."""
    from .feedback import records
    system = getattr(rom, 'system_id', 'gb')
    if imported:
        own = _gameplay_entries(rom)
        shared = record_for(system, rom, ENGINE_REV).get('rom_entries', [])
    else:
        own = set()
        for row in records(system, rom.sha256, 2):
            pc, bank = row.address, row.auxiliary
            offset = bank*0x4000 + (pc & 0x3fff)
            span = min(len(row.data), 0x4000 - (pc & 0x3fff))
            if (pc < 0x8000 and bank < len(rom.data)//0x4000 and
                    row.data and rom.data[offset:offset+span] == row.data[:span]):
                own.add((bank, pc))
        shared = bundled_record(system, rom, ENGINE_REV).get('rom_entries', [])
    return own | _bank_entries(rom, imported=imported) | read_entries(_verified_trace(rom), len(rom.data)) | {
        (bank, address) for bank, address in shared
        if bank < len(rom.data) // 0x4000 and address < 0x8000}


def _embed_notices_and_identity(project: Path, sha256: str) -> None:
    """The licence page (102) and the ROM identity marker (104) of the program. The marker is how the converter knows an
    export without its report (Compiled Games, the multiplayer lobby, Delete game). Windows links the two through
    game_resources.rc, Linux through embed_resources: both must name both."""
    (project / 'game_identity.bin').write_bytes(export_identity_marker(sha256))
    from .resources import embed_resources
    embed_resources(project, {102: project / 'game_legal.md', 104: project / 'game_identity.bin'})
    with (project / 'game_resources.rc').open('a', encoding='utf-8') as resource:
        resource.write('102 RCDATA "game_legal.md"\n104 RCDATA "game_identity.bin"\n')


def memory_summary(rom: GameBoyRom) -> dict:
    trace = _verified_trace(rom)
    return {"sha256": rom.sha256, "directory": str(library_root(rom.system_id) / rom.sha256),
            "trace_bytes": trace.stat().st_size if trace else 0,
            "known": bool(_known_entries(rom)),
            "bundled_rom_entries": len(record_for(rom.system_id, rom, ENGINE_REV).get('rom_entries', [])),
            "kind": "headless_observed_entries"}


def list_memory(variant: GameBoyVariant = DMG) -> list[dict]:
    result = []
    for folder in sorted(library_root(variant.system_id).glob("*")):
        if not folder.is_dir() or not re.fullmatch(r"[0-9a-f]{64}", folder.name):
            continue
        try:
            record = json.loads((folder / "trace.json").read_text(encoding="utf-8"))
            trace = _trace_from_record(folder, record, folder.name)
            if trace is None or not trace.stat().st_size:
                continue
            result.append({"title": record.get("title") or variant.name, "sha256": folder.name,
                           "trace_bytes": trace.stat().st_size, "directory": str(folder)})
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return result


def convert_game_boy(rom_path: Path, *, title: str | None = None, output: Path | None = None,
                     profile: Path | None = None, passes: int = 3, frames: int = 3600,
                     backend: str = "banked", language: str = "en", cover: Path | None = None,
                     boxart_dir: Path | None = None, online_cover: bool = True,
                     use_cover: bool = True, icon_tags: bool = True,
                     gb_deep_validation: bool = True,
                     gb_parallel_games: int = 1,
                     standard_override: str | None = None,
                     scan_level: str | None = None,
                     variant: GameBoyVariant = DMG,
                     emit: Callable[[str], None] = print) -> Path:
    from .scan_levels import gameboy_budget
    level = resolve_scan_level(scan_level)
    scan = gameboy_budget(level)
    if output is None:
        return convert_single(rom_path, games_root(), title=title, cover=cover, profile=profile,
            passes=passes, frames=frames, backend=backend, language=language,
            boxart_dir=boxart_dir, online_cover=online_cover, use_cover=use_cover,
            icon_tags=icon_tags, gb_deep_validation=gb_deep_validation, scan_level=level,
            standard_override=standard_override, emit=emit)
    if profile is not None:
        raise ConversionError(f"{variant.name} does not use Master System TOML profiles.")
    if standard_override not in (None, variant.model):
        if variant is DMG:
            raise ConversionError("This Game Boy profile supports original DMG hardware only.")
        raise ConversionError("This profile supports Game Boy Color hardware only.")
    check_run_budget(passes, frames, "Choose 1–10 passes and 1–10000 frames per test.")
    if gb_parallel_games < 1:
        raise ConversionError("Concurrent games must be at least 1.")
    compile_jobs, cpu_workers = _gb_parallelism(gb_parallel_games)
    started = time.perf_counter()
    stage_seconds = dict(setup=0.0, discovery=0.0, translation=0.0, build=0.0,
                         coverage_probes=0.0, cpu_validation=0.0, packed_replay=0.0, state_checks=0.0)
    rom = read_game_boy_rom(rom_path, variant)
    title = title or re.sub(r"\s*\([^)]*\)", "", rom.path.stem).strip()
    name = slug(title)
    storage_id = f"{name}-{rom.sha256[:12]}"
    project = ROOT / ".build" / f"{variant.system_id}_{name}_{rom.sha256[:12]}_{ENGINE_REV[:8]}"
    project.mkdir(parents=True, exist_ok=True)
    destination = output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    from .feedback import ingest
    gameplay_feedback = ingest(variant.system_id, rom.sha256, destination, emit=emit)
    emit(f"ROM: {title}, {len(rom.data) // 1024} KB, CRC32 {rom.crc32:08X}; {variant.name} {'DMG' if variant is DMG else 'CGB'}.")
    if gb_deep_validation:
        emit("Game Boy deep CPU validation enabled: extra instruction-by-instruction play checks "
             "add conversion time depending on the game. Native discovery is unchanged.")
    artwork = prepare_game_icon(project, rom.path, title,
        boxart_dir or ROOT / "BoxArt" / variant.box_art, explicit=cover,
        online=online_cover, enabled=use_cover,
        cache_directory=boxart_cache_directory(variant.system_id),
        tags=(), system_id=variant.system_id, emit=emit)
    engine, compiler, sdl, cmake, generator = _dependencies(emit)
    (project / "rom.gb").write_bytes(rom.data)
    metadata = write_game_metadata(project, title, executable_name(title),
                                   light_phaser=False, icon=artwork["embedded"],
                                   standard=variant.model, system_id=variant.system_id)
    from .notices import notice_text
    (project / "game_legal.md").write_text(notice_text(variant.system_id), encoding="utf-8")
    _embed_notices_and_identity(project, rom.sha256)
    stage_seconds['setup'] = time.perf_counter() - started
    stage_started = time.perf_counter()
    trace_input = _verified_trace(rom)
    observed_entries = _known_entries(rom)
    # What only the shared banks gave: counted in the report, apart from this PC's own paths.
    received_entries = len(observed_entries - _known_entries(rom, imported=False))
    static_entries = branch_entries(rom.data)
    imported_entries = len(observed_entries)
    if imported_entries:
        emit("Verified ROM-specific Game Boy entry trace found in the converter library.")
    emit(f"Game Boy extended discovery: {len(static_entries)} ROM branch entries; "
         f"{imported_entries} previously observed entries.")
    trace_input = project / 'compilation-entries.trace'
    # Quick skips the varied replay and the deep CPU comparison; extended and
    # thorough add reproducible pseudo-random routes seeded from the exact ROM.
    gb_deep_validation = bool(gb_deep_validation and scan['deep_allowed'])
    long_routes = ()
    if scan['route_count']:
        from .random_routes import long_routes as pseudo_random_routes
        long_routes = pseudo_random_routes(variant.system_id, rom.sha256, count=scan['route_count'],
                                           frames=scan['route_frames'], two_players=False)
        emit(f"Game Boy scan level {level}: {len(long_routes)} reproducible pseudo-random routes of "
             f"{long_routes[0].frames} frames.")
    scenarios = probe_scenarios(frames, varied=scan['varied'], long_routes=long_routes)
    stage_seconds['discovery'] = time.perf_counter() - stage_started
    checks: list[dict] = []
    final_checks: list[dict] = []
    executable = build_executable(project / 'build', 'game')
    trace_out = project / "observed.trace"
    # Entries the probes themselves reached: imported hints join the library
    # only from here, never because they were offered.
    reached: set[tuple[int, int]] = set()
    for number in range(1, passes + 1):
        timings.begin_pass(number)
        compilation_entries = observed_entries | static_entries
        write_entries(trace_input, compilation_entries)
        emit(f"Game Boy pass {number}/{passes}: static SM83 translation and build…")
        command: list[str | Path] = [compiler, project / "rom.gb", "-o", project,
            "--runtime-dir", engine / "runtime", "--output-prefix", "game", "--no-comments",
            "--progress-json", project / "progress.jsonl"]
        if compilation_entries:
            command += ["--use-trace", trace_input]
        stage_started = time.perf_counter()
        with timings.phase('code_generation'), preserve_unchanged_sources(project):
            run(command, log=project / "build.log", timeout=1800)
            adapt_generated_project(project, storage_id, rom.sha256, title, variant=variant)
            boundary = adapt_bank_boundaries(project)
            shared_bodies = share_native_bodies(project)
            compact_dispatch = compact_generated_dispatch(project)
        stage_seconds['translation'] += time.perf_counter() - stage_started
        stage_started = time.perf_counter()
        with timings.phase('compile'):
            profile_used, profile_reason = install_profile(project, variant.model)
            if profile_reason:      # empty when the measure does not exist for this compiler
                emit(f"Game Boy runtime profile: {profile_reason}." if profile_used else
                     f"WARNING: Game Boy runtime profile NOT applied: {profile_reason}. The game is complete; its runtime is built without this speed measure.")
            run([cmake, "-S", project, "-B", project / "build", "-G", generator, *cmake_target_args(),
                 "-DGBRECOMP_GENERATED_OPT_LEVEL=2",
                 f"-DGBRECOMP_GENERATED_COMPILE_JOBS={compile_jobs}",
                 f"-DCMAKE_PREFIX_PATH={sdl.as_posix()}",
                 f"-DRR_GB_PGO={'ON' if profile_used else 'OFF'}"],
                log=project / "build.log", timeout=600)
            run([cmake, "--build", project / "build", "--config", "Release", "--parallel", str(compile_jobs)],
                log=project / "build.log", timeout=1800)
        if not executable.is_file():
            raise ConversionError("Game Boy generated project produced no executable.")
        stage_seconds['build'] += time.perf_counter() - stage_started
        final_checks = []
        for scenario in scenarios:
            scenario_trace = project / f'observed-{scenario.name}.trace'
            stage_started = time.perf_counter()
            with timings.phase('native_runs'):
                check = _probe(executable, project, scenario.frames or frames, scenario_trace, scenario,
                               project / f'frames-{scenario.name}.csv')
            check['wall_seconds'] = round(time.perf_counter() - stage_started, 6)
            stage_seconds['coverage_probes'] += check['wall_seconds']
            check['pass'] = number
            final_checks.append(check)
            checks.append(check)
            found = read_entries(scenario_trace, len(rom.data))
            reached |= found
            observed_entries.update(found)
            steps = (check['ram_stub_instructions'] + check['ram_single_step_instructions']
                     + check['highmem_stub_instructions'])
            emit(f"Game Boy {scenario.name}: {check['interpreter_cycles']} fallback cycles, "
                 f"{check['fallback_sites']} sites in {frames} tested frames"
                 + (f"; {steps} WRAM/HRAM and 0xFF00-0xFF7F instructions executed one by one (counted apart)." if steps else "."))
        write_entries(trace_out, observed_entries)
        if all(check['interpreter_cycles'] == 0 for check in final_checks):
            steps = max(check['ram_stub_instructions'] + check['ram_single_step_instructions']
                        + check['highmem_stub_instructions'] for check in final_checks)
            emit('Game Boy: zero interpreter cycles across all tested scenarios'
                 + (f", but up to {steps} WRAM/HRAM and 0xFF00-0xFF7F instructions per scenario run one by one: "
                    "native ROM code is not the whole story here." if steps else "."))
            break
        if number == passes:
            break
        new_entries = observed_entries - compilation_entries
        if not new_entries:
            emit("No new ROM entries to compile; remaining fallback stays reported.")
            break
        emit(f"Game Boy: adding {len(new_entries)} observed ROM entries to the next pass.")
    timings.end_passes()
    require_moving_main_route(final_checks)
    full_length = bool(gb_deep_validation and level in FULL_VALIDATION_LEVELS)
    validation_mode = 'full' if full_length else 'deep' if gb_deep_validation else 'standard'
    emit(f"Comparing generated execution with the reference CPU ({validation_mode})…")
    comparison_scenarios = cpu_validation_scenarios(frames, deep=gb_deep_validation, full=full_length, long_routes=long_routes)
    for scenario, comparison_frames in comparison_scenarios:
        emit(f"Game Boy CPU {scenario.name}: comparing {comparison_frames} frames "
             "instruction by instruction…")

    def compare_one(item: tuple[ProbeScenario, int]) -> dict:
        scenario, comparison_frames = item
        check_started = time.perf_counter()
        cpu_comparison = _cpu_compare(executable, project, comparison_frames, scenario)
        # Gate G4: `frames` is what was compared with the reference, `scenario_frames` the length of the final scenario of the
        # probes; they are equal when the scenario was compared over its whole length.
        return {'scenario': scenario.name, 'frames': comparison_frames, 'scenario_frames': scenario_frames(scenario, frames),
                'input_script': scenario.input_script, 'result': cpu_comparison,
                'wall_seconds': round(time.perf_counter() - check_started, 6)}

    stage_started = time.perf_counter()
    with timings.phase('reference_runs'):
        if gb_deep_validation and cpu_workers > 1 and len(comparison_scenarios) > 1:
            with ThreadPoolExecutor(max_workers=cpu_workers) as executor:
                cpu_checks = list(executor.map(compare_one, comparison_scenarios))
        else:
            cpu_checks = [compare_one(item) for item in comparison_scenarios]
    stage_seconds['cpu_validation'] += time.perf_counter() - stage_started
    for check in cpu_checks:
        emit(f"Game Boy CPU {check['scenario']}: matching for {check['frames']} frames.")
    # Gate G5: the compressed copy of the build, as publication delivers it, is replayed on the same routes and must give
    # the verdict of the reference on each.
    stage_started = time.perf_counter()
    with timings.phase('packed_replays'):
        delivered = replay_delivered(executable, project, comparison_scenarios,
                                     {check['scenario']: check['result'] for check in cpu_checks}, _cpu_compare, emit,
                                     workers=cpu_workers if gb_deep_validation else 1)
    stage_seconds['packed_replay'] += time.perf_counter() - stage_started
    # Gate G6: a state taken in one process of that same compressed copy continues the game in a fresh one, and damaged or missing
    # states are refused. A failure is reported (`game_states.fresh_process_verified` false) and does not stop the conversion.
    stage_started = time.perf_counter()
    with timings.phase('state_checks'):
        state_evidence = state_checks(delivered.path, project / 'state-checks', emit)
    stage_seconds['state_checks'] += time.perf_counter() - stage_started
    cartridge = cartridge_record(rom.data)
    remembered = project / 'remembered.trace'
    write_entries(remembered, _known_entries(rom, imported=False) | reached)
    _remember_trace(rom, remembered)
    # A machine that shares schema 3 records keeps its own record of what the library now holds, and the report names it.
    shared_module = schema3_module(rom.system_id)
    knowledge = None
    if shared_module:
        record, truncated = shared_module.remember(rom.sha256, len(rom.data),
                                                   read_entries(_verified_trace(rom), len(rom.data)))
        knowledge = shared_module.knowledge_block(record, truncated, received_entries)
    generated = json.loads((project / "game_metadata.json").read_text(encoding="utf-8"))
    report = {"tool": "Retro-Recomp", "version": __version__, "system": {"id": variant.system_id, "name": variant.name},
        "scan_level": level, "long_routes": [route.metadata() for route in long_routes],
        "rom": rom.metadata(), "backend": "gb-recompiled-sm83", "compiler": {"url": ENGINE_URL,
            "revision": ENGINE_REV, "license": "MIT"},
        "native_coverage": {"translated_functions": len(generated.get("functions", [])),
            "static_scan": "all_banks_and_short_branches", "percent": None,
            "static_branch_entries": len(static_entries), "imported_entries": imported_entries,
            "observed_rom_entries": len(observed_entries)},
        "generated_build": {"shared_bodies": shared_bodies, "dispatch": compact_dispatch,
                            "bank_boundaries": boundary, "reuse_identical_sources": True},
        "writable_native_helpers": {"guard": "live instruction signature per added instruction; data operands remain live",
            "scope": "WRAM/HRAM store-and-increment, unrolled copies, LCD-safe copy/fill and HRAM interrupt/DMA page-selection helpers (named routines, live signature); unknown/changed code keeps fallback. Other WRAM/HRAM code is executed one instruction at a time from its live bytes by two counted executors, the pinned runtime's RAM stub and a single-instruction executor (loads, 8/16-bit arithmetic, rotates, stack and the CB-prefixed rotates, shifts, BIT, RES and SET; checked against the reference CPU; not HALT, STOP, RST or illegal opcodes, which stay in the interpreter); code run from 0xFF00-0xFF7F goes through the pinned runtime's high-memory stub, also one instruction at a time and counted, and that stub does execute RST 00 to RST 38. That is neither native code nor an interpreter session: each scenario of final_checks reports its instructions and cycles apart (ram_stub_*, ram_single_step_*, highmem_stub_*), and the native-code claim of the report is false while they are not zero. The counts cover the generated dispatch only: the same stubs called by the pinned interpreter inside an interpreter session are part of that session and sit in its instruction and cycle figures (interpreter use, already shown). The pinned runtime's HRAM stub, which recognises the complete OAM-DMA wait routine by its bytes and runs it as one helper like the guarded helpers above, is not counted"},
        **delivered.report_fields(),
        "final_checks": final_checks, "history": checks,
        "native_validation": {"passed": True, "cpu_differential": cpu_checks[0]['result'],
            "mode": validation_mode, "full_length": full_length, "scenarios": cpu_checks, **delivered.validation_fields(),
            # the frames of the first comparison (the boot); each comparison says its own in `scenarios`
            "frames": cpu_checks[0]["frames"], "hardware_accuracy": False, "full_game": False},
        "reference_vdp_trace_match": None,
        "video_model": {"standard": variant.model, "visible_pixels": [160, 144],
            "palette": ("monochrome grayscale by default; F5 switches directly to/from classic green" if variant is DMG
                        else "the game's own palettes, neutral expansion of the 5-bit channels"),
            "hardware_accuracy_validated": False},
        "hardware_adaptations": {"apu": ["live_envelope_mix", "pulse_retrigger_duty_phase", "noise_shift_14_15_clock_stop"],
            "state_layout_changed": False, "independent_full_hardware_validation": False},
        # Gate G2: the cartridge's mapper and the sound unit are C models of the runtime, listed apart from the CPU and uncounted;
        # the cartridge's memory layout is what the delivered file keeps (saves.cartridge_memory).
        "hardware_devices": device_entries(cartridge), "cartridge_memory": cartridge_memory(cartridge),
        "input_players": 1, "game_states": {"supported": True, "save_key": "F8", "load_key": "F9",
            "slots": 1, "rom_identity": "sha256", **state_evidence},
        "artwork": artwork, "windows_metadata": metadata,
        "game_tags": [], "peripheral": {"type": "joypad", "hardware_accuracy_validated": False},
        "runtime_learning": True, "runtime_feedback": gameplay_feedback, "library_identity": rom.sha256,
        **({"knowledge": knowledge} if knowledge else {}),
        "host_timing": {"audio_backlog_target_ms_default": 20, "audio_callback_frames_requested": 256,
            "audio_startup": "one_device_period_plus_10ms", "audio_native_format": True,
            "apu_sample_rate": 44100,
            "input_before_cpu_slice": True, "live_joyp_refresh_interval_us": 1000,
            "generated_optimization_level": 2, "physical_latency_measured": False},
        "build_executable": str(executable), "executable": executable.name, "toolchain": toolchain_description(),
        "runtime_profile": {"applied": profile_used, "reason": profile_reason},
        "build_directory": str(project),
        "stage_seconds": {key: round(value, 6) for key, value in stage_seconds.items()},
        "conversion_wall_seconds": round(time.perf_counter() - started, 6)}
    write_report(destination / "conversion-report.json", report)
    emit("Game Boy CPU comparisons passed. Hardware and full gameplay remain unverified.")
    if profile_reason and not profile_used:     # said again at the end, where it is read (1.15.0 to 1.15.6 built without it and only the log's middle knew)
        emit(f"WARNING: built without the recorded runtime profile (report field runtime_profile): {profile_reason}.")
    emit(f"Game Boy conversion: {report['conversion_wall_seconds']:.1f}s total; "
         f"translation {stage_seconds['translation']:.1f}s, build {stage_seconds['build']:.1f}s, "
         f"coverage tests {stage_seconds['coverage_probes']:.1f}s, "
         f"CPU validation {stage_seconds['cpu_validation']:.1f}s ({validation_mode}).")
    return executable
