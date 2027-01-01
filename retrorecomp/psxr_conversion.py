"""A PlayStation disc on the machine's second core, PSXRecomp (psxr_engine.py): the conversion.

`trial` reads the disc with this machine's own reader (every container it knows, an EBOOT included), translates the disc's boot program and the
player's BIOS to C, builds the engine with them, plays routes hidden and silent, and counts what ran as native code and what the engine's interpreter
ran. The checks run a build with the engine's debug server; the game a player opens is a second build without it, played on the same routes in our own
window, hidden (psxr_window.py), and it must do what the checked one did (`same_console`). `convert` is the converter the batch calls for this core
(machine_cores.Core.converter): it runs `trial`, writes the report (psxr_report.py) and gives the finished game back, unless `bars` says why not.

What the figures say: the share of retired R3000A instructions run by translated code, on those routes only. The engine keeps its own
timing, chips and pictures: nothing here says CPU fidelity, hardware fidelity or latency, and no route is compared with another emulator or a console.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import time
from pathlib import Path

from . import __version__, psxr_engine
from .core import ConversionError
from .hidden_runs import REAL_PADS_OFF

MEASURED = 'Nothing was published, the present export is untouched. {reasons} What this core measured: {report}'
TARGET = 'psx-game'
EXE = 'RetroPsxr'
# Frames of the BIOS's introduction this core skips, so that a route's presses fall on the screens they fall on with Beetle PSX: read on the
# same pictures of both cores (22 December 2026), Tomba! with the SCPH-5501 and WipEout 2097 with the SCPH-5502, the same number on both.
SKIPPED_INTRODUCTION = 840
TRACE = ('translated instructions', 'interpreted instructions', 'RAM', 'sound', 'pictures')     # a line of psxr_main.c's trace_frame
CAPTURE_FRAMES = 60             # how often an observation run writes down the code it sees in RAM
STEP_FRAMES = 60                # a hidden run plays this many frames at a time, then waits for the converter
HELD = '1h'                     # PSX_X_DEBUG_PAUSE: the game answers to `pause` and `step`, and waits at its first frame (psxr_engine.FIXES)
INTRODUCTION_FRAMES = 1200       # by then the BIOS has started the game (frame 789 with the SCPH-5501, 665 with the SCPH-5502)
# The BIOS's shell, the program of its introduction: where LoadRunShell of the three version 3.0 images takes it, puts it and how much it copies;
# its code ends before SHELL_CODE_BYTES (the window of the engine's profiles, bios/SCPH5501.toml), its tables and pictures follow.
SHELL_IN_BIOS, SHELL_IN_RAM, SHELL_BYTES, SHELL_CODE_BYTES = 0x18000, 0x80030000, 0x67FF0, 0x2B000
RETURN = 0x03E00008              # jr ra
NOTICES_RC, BIOS_RC = 'notices.rc', 'bios.rc'
CONVERTER = 'RR_PSXR_CONVERTER'  # to a hidden game, the process it ends with: this converter (psxr_main.c, `watch_converter`)
INTERNAL_RESOLUTION = '1x'
BIOS_RESOURCE = 104              # the player's BIOS in the program, as in the other core's games (psx_build.py) and in psxr_main.c
# The engine's sampler of guest time, which its diagnostics start, cuts the intervals between two looks at the devices (psx_cycles.c), so the
# console it watches is not quite the one a player gets: Tomba!'s RAM and count parted at blank 3120 of a start through the introduction.
NO_SAMPLER = {'PSX_GCP_PERIOD': '0'}
QUIET = {'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', **REAL_PADS_OFF}
HIDDEN = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name == 'nt' else 0
# The routes' pad words are libretro's bits; the engine's are the console's own (active low).
CONSOLE_BIT = {0: 14, 1: 15, 2: 0, 3: 3, 4: 4, 5: 6, 6: 7, 7: 5, 8: 13, 9: 12, 10: 10, 11: 11, 12: 8, 13: 9, 14: 1, 15: 2}
STEP_LIMIT = 2000               # segments the engine's input route holds are fewer than this (checked when they are given)
COPY = 1 << 22
DISC_FILE = re.compile(r'disc\d+(-\d+)?\.(cue|bin|sbi|part)|discs\.m3u')       # what write_discs and psxr_pack.cpp write, and nothing else
POLL = 0.25                     # the longest wait between two questions to the game, in seconds: it closes the connection after each answer


class NothingPublished(ConversionError):
    """The end of a conversion that measured the game and publishes nothing: no failure, and never converted again (batch.py)."""
    nothing_published = True


def console_word(word: int) -> int:
    """A libretro pad word as the console's: 0 for a pressed button."""
    out = 0xFFFF
    for bit, pin in CONSOLE_BIT.items():
        if word >> bit & 1:
            out &= ~(1 << pin)
    return out


def route_segments(script: str, frames: int, skipped: int) -> tuple[int, list[tuple[int, int]]]:
    """(the frame of the first press, [(frames held, the console's pad word)]) of a route's script (psx_conversion.routes), `skipped` frames
    earlier. A route without input gives no segment."""
    rows = [(int(at) - skipped, int(pad, 16)) for at, pad, _ in (line.split() for line in script.splitlines() if line.strip())]
    rows = [(max(1, at), word) for at, word in rows if at < frames]
    if not any(word for _, word in rows):
        return 0, []
    out = []
    for (at, word), (then, _) in zip(rows, rows[1:] + [(frames, 0)]):
        if then > at:
            out.append((then - at, console_word(word)))
    return rows[0][0], out


def jal_seeds(exe: bytes) -> list[int]:
    """Where functions of a PS-X EXE start, as far as it says so itself: its entry and the target of every JAL word of its text that falls
    inside it (some are data that look like one; the translator's own search takes care of them)."""
    from .psx_disc import PsExe
    head = PsExe.parse(exe)
    load, text = head.load, exe[0x800:0x800 + head.size]
    seeds = {head.pc & ~3}
    for offset in range(0, len(text) - 3, 4):
        word, = struct.unpack_from('<I', text, offset)
        if word >> 26 == 3:
            target = (load + offset) & 0xF0000000 | (word & 0x03FFFFFF) << 2
            if load <= target < load + len(text):
                seeds.add(target)
    return sorted(seeds)


def shell_record(image: bytes) -> dict:
    """The BIOS's shell (its introduction and its menus) as `overlay_code` is given code that came from a disc. The BIOS copies it to RAM and
    the engine's profiles translate the rest of the BIOS only, so the interpreter ran 144 million instructions of it before Tomba! began.
    Its functions are the ones the player's image names itself: where it starts, the targets of its JAL words, and, just after the end of
    another function, an address made in two words or a word of its tables. Like any code of a disc, a translation runs only while the words
    in RAM are the ones it was made from: a start that was no function costs a translation nobody calls."""
    base = SHELL_IN_RAM
    whole = image[SHELL_IN_BIOS:SHELL_IN_BIOS + SHELL_BYTES]
    words = struct.unpack(f'<{len(whole) // 4}I', whole)
    code = words[:SHELL_CODE_BYTES // 4]
    starts, named = {base}, set(words)
    for index, word in enumerate(code):
        if word >> 26 == 3:                                     # JAL
            starts.add(base & 0xF0000000 | (word & 0x03FFFFFF) << 2)
        elif word >> 26 == 15:                                  # LUI, then the ADDIU that ends the address
            low = next((other for other in code[index + 1:index + 12] if other >> 26 == 9 and other >> 21 & 31 == word >> 16 & 31), None)
            if low is not None:
                named.add(((word & 0xFFFF) << 16) + (low & 0xFFFF) - ((low & 0x8000) << 1) & 0xFFFFFFFF)
    end = base + 4 * len(code)
    starts |= {value for value in named if base + 8 <= value < end and not value & 3 and code[(value - base) // 4 - 2] == RETURN}
    functions, entry = [f'0x{value:08X}' for value in sorted(starts) if base <= value < end], f'0x{base:08X}'
    return {'schema': 'psxrecomp overlay capture v3', 'load_addr': entry, 'size': 4 * len(code), 'guard_bytes': 0,
            'bytes_b64': base64.b64encode(whole[:4 * len(code)]).decode('ascii'), 'executed_pcs': [], 'dispatch_entry_pcs': [entry],
            'dispatch_entry_segments': {'kuseg': [], 'kseg0': [entry], 'kseg1': []}, 'function_entry_pcs': functions, 'seeds': [entry]}


def write_discs(path: Path, folder: Path) -> list[str]:
    """Every disc of the game as the engine reads it, a sheet and its images, from whatever the player gave (an EBOOT is inflated, a CHD
    decoded): the names of the sheets in `folder`, in the discs' order."""
    from . import psx_disc, psx_pack
    entries, sheets = psx_pack.entries(path)
    if not all(sheet.endswith('.cue') for sheet in sheets):
        raise ConversionError('PSXRecomp: a CloneCD image is not read by this core yet; a CUE/BIN, CHD or EBOOT is.')
    folder.mkdir(parents=True, exist_ok=True)
    for there in folder.iterdir():                          # the record of a protection (.sbi) the player took away would still be read beside the sheet
        if DISC_FILE.fullmatch(there.name) and there.name not in {entry.name for entry in entries}:
            there.unlink()
    for index, sheet in enumerate(sheets):
        stem = sheet.removesuffix('.cue')                  # disc1.cue, disc1-1.bin, disc1.sbi
        _write_disc(path, index, [entry for entry in entries if entry.name.partition('.')[0].partition('-')[0] == stem], folder)
    return sheets


def _write_disc(path: Path, index: int, entries, folder: Path) -> None:
    from . import psx_disc
    disc = psx_disc.open_disc(path, index)
    try:
        sources = iter(disc.sources)
        for entry in entries:
            target = folder / entry.name
            if entry.kind == 'text':
                target.write_bytes(entry.text)
                continue
            source = next(sources) if entry.name.endswith('.bin') else None
            # An image is kept when its size is right: the folder has the digest of its sectors in its name. A record (.sbi) is not in that digest, and
            # two of them can have the same size.
            if source is not None and target.is_file() and target.stat().st_size == entry.size:
                continue
            part = target.with_suffix('.part')
            with open(part, 'wb') as out:
                if entry.kind == 'raw':
                    with open(entry.path, 'rb') as held:
                        held.seek(entry.offset)
                        left = entry.size
                        while left:
                            block = held.read(min(COPY, left))
                            if not block:
                                raise ConversionError(f'{entry.path.name} is cut short.')
                            out.write(block)
                            left -= len(block)
                else:
                    for at in range(0, entry.size, COPY):
                        out.write(source.read(at, min(COPY, entry.size - at)))
            os.replace(part, target)
    finally:
        disc.close()


def read_too_early(sources) -> list[str]:
    """Where translated code still gives an instruction the new value of a register loaded just before it, the console the old one: the addresses of the loads, as the translator, with
    our lines in it, wrote them in the C (psxr_engine.AFTER_A_LOAD). Data taken for code can have the shape; no known game needs one of them."""
    return sorted({f'0x{address}' for source in sources for address in psxr_engine.READ_TOO_EARLY.findall(source.read_text(encoding='utf-8', errors='replace'))})


def translated(said: str, sources) -> dict:
    """How many functions the translator made, and how many of them it left as a stop: an address it could not translate strictly (most are
    data that looked like a function). A game that reaches one of those stops there, so the count is kept in the report."""
    import re
    functions = max((int(number) for number in re.findall(r'Generated (\d+) functions', said)), default=None)
    stops = sum(len(re.findall(r'\{\s*psx_unknown_dispatch\(cpu, 0x', source.read_text(encoding='utf-8', errors='replace'))) for source in sources)
    return {'functions': functions, 'functions_left_as_a_stop': stops,
            'loads_read_too_early': read_too_early(sources)}


# The checks compilers write after a division: `break 7` for a divisor of zero, `break 6` for a result too large. A console freezes there, and no finished game gets there.
DIVISION_CHECKS = (6, 7, 6 << 10, 7 << 10)
BREAK_COMMENT = re.compile(r'/\* break\((\d+)\) [^*]* \*/(?=  /\* 0x([0-9A-F]{8}): )')
OWN_BREAK = 'This game needs Beetle PSX: PSXRecomp does not run its BREAK instruction.'
OWN_BREAK_DETAIL = 'This game uses the processor\'s BREAK instruction for itself (at 0x{pc}, code 0x{code}), and PSXRecomp cannot give it to the game\'s own handler. Convert it with Beetle PSX.'


NOTHING_SHOWN = 'This game needs Beetle PSX: on PSXRecomp it shows no picture and plays no sound.'


class NeedsOtherCore(ConversionError):
    """The short sentence is the game's, for its row; `detail` is the log's."""

    def __init__(self, message: str, detail: str):
        super().__init__(message)
        self.detail = detail


def keep_own_breaks(sources) -> int:
    """The engine's translator writes nothing but a comment for BREAK. Where it is not a check of a division, the C of the game gets RR_OWN_BREAK there (psxr_translated.h): the game's
    own handler answers it (psxr_break.h), and the checks see whether the game ever comes to one that it cannot. Many programs hold one after their end, or have data that looks like one: only one that runs refuses a game. How many."""
    kept = 0

    def own(match):
        nonlocal kept
        if int(match[1]) in DIVISION_CHECKS:
            return match[0]
        kept += 1
        return f'RR_OWN_BREAK(0x{int(match[1]):05X}u, 0x{match[2]}u);'
    for source in sources:
        text = source.read_text(encoding='utf-8', errors='surrogateescape')
        if (marked := BREAK_COMMENT.sub(own, text)) != text:
            source.write_text(marked, encoding='utf-8', errors='surrogateescape', newline='\n')
    return kept


def refuse_own_break(folder: Path) -> None:
    """After a route: it stopped at a BREAK that no handler of the game's could answer (psxr_break.h). After any check of the finished game, which goes on (psxr_main.c,
    rr_own_break): it said it. Those that go through the BIOS's introduction play further than some routes."""
    said = (folder / 'run.log').read_text(encoding='utf-8', errors='replace') if (folder / 'run.log').is_file() else ''
    stop = re.search(r'^(?:(?:FATAL: )?BREAK @ PC=|The game came to a BREAK instruction of its own \(at )(0x[0-9A-F]{8}), code[= ](0x[0-9A-F]{5})', said, re.M)
    if not stop or int(stop[2], 16) in DIVISION_CHECKS:         # a division by zero, where a console stops too: nothing the other core would do better
        return
    raise NeedsOtherCore(OWN_BREAK, OWN_BREAK_DETAIL.format(pc=stop[1][2:], code=stop[2][2:]))


def refuse_nothing_shown(disc: int, played: dict[str, dict]) -> None:
    """`played`: what the finished game counted on each route that starts on disc `disc`. No picture that is not black and no sound either, on every one of them: the game never began
    (Resident Evil 2 on 29 December 2026, while its other disc played: hence a disc at a time). One of the two signs is no fault: a game may open in the dark, or in silence."""
    if played and not any(row['pictures_not_black'] or row['frames_with_sound'] for row in played.values()):
        raise NeedsOtherCore(NOTHING_SHOWN, f'From disc {disc}, every picture is black and nothing is heard on ' + ', '.join(f'{name} ({row["frames"]} frames)' for name, row in played.items())
                             + ': the game does not start on PSXRecomp. Convert it with Beetle PSX.')


def boot_program(path: Path, index: int = 0) -> tuple[str, bytes]:
    """(the boot program's name on disc `index` of the file, its bytes), as the disc reader identifies it."""
    from . import psx_disc
    disc = psx_disc.open_disc(path, index)
    try:
        boot = psx_disc.identity(disc).boot
        iso = psx_disc.Iso9660(disc)
        return boot.rsplit('\\', 1)[-1], iso.read(iso.find(boot))
    finally:
        disc.close()


def game_config(project: Path | None, item, title: str, boot: str, exe: bytes, sheets: list[str], profile: Path | None) -> str:
    """The engine's description of the game: what the disc says and nothing written for one title. Every path is whole: the translator looks
    for the root of a git checkout above a relative one. `project` None: the description a player's game carries, which has no path of this PC
    and no disc: the game adds the line of its discs at each start (psxr_main.c, `describe_game`), so its [game] comes last."""
    from .psx_disc import PsExe
    head = PsExe.parse(exe)
    place = Path() if project is None else project

    def text(value) -> str:
        return json.dumps(value.as_posix() if isinstance(value, Path) else value, ensure_ascii=True)
    game = (
        '[game]', f'name = {text("".join(c for c in title if c.isascii() and (c.isalnum() or c == " ")).strip() or "Game")}',
        f'id = {text(item.serial or boot)}', 'players = 2',
        f'exe = {text(place / boot)}', *(() if project is None else [f'discs = {json.dumps([(project / "disc" / sheet).as_posix() for sheet in sheets])}']),
        f'load_address = "0x{head.load:08X}"', f'entry_pc = "0x{head.pc:08X}"',
        f'text_size = "0x{head.size:08X}"', f'stack_base = "0x{head.sp or 0x801FFFF0:08X}"', '')
    return '\n'.join((
        '[recompiler]', f'seeds = {text(place / "seeds.txt")}', f'out_dir = {text(place / "generated")}', 'strict = true',
        *(() if profile is None else [f'bios_config = {text(profile)}']), '',
        # The routes skip the BIOS's introduction (`bios_hle`), as `routes` counts from the game; `introduction` plays it in a run of its own.
        '[runtime]', f'window_title = {text(EXE)}', f'memcard_dir = {text(place / "cards")}', 'overlay_cache = true', 'bios_hle = true', '',
        '[video]', 'renderer = "software"', 'aspect_ratio = "4:3"', '', '[controller]', 'default_mode = "digital"', '', *game))


def project_cmake(engine: Path, project: Path, boot: str, sdl: Path, bios: Path, images: dict[str, Path], overlays: Path | None = None,
                  *, checked: bool) -> str:
    """`PSX_NATIVE_CPU_SPANS` is off: by default the engine gives its translated code an approximate clock (a cycle an instruction, nothing for
    the instruction cache, `psx_native_span.h`) while its interpreter counts them, so the same code took another time once translated, and the
    whole console with it (found on 26 December 2026: Tomba!'s introduction, translated, parted from the interpreted one before frame 60).
    `PSX_NATIVE_STATIC_CALLS` and `PSX_NATIVE_TAIL_CHAINS`, the engine's own and off by default there, change no timing: a function whose code was
    compared with the RAM is not compared again before a write to its pages, and a call goes to the next function without a return to the dispatcher.

    `images`: the player's BIOS by its profile's name ({} for the free one); the engine's build leaves out a profile whose image it is not
    shown, with a warning only, and the game would then run on the free BIOS (found on 22 December 2026: `linked_bioses` checks it). `checked`:
    with the engine's debug server and its diagnostic rings (one is a thread that stops the game's a thousand times a second). A game a player
    opens has neither: the engine leaves them out in its `release` mode alone, whatever a target asks for in another, so the mode is set here
    and `psxr_engine.check_player_build` reads what the build got (until 22 December 2026 the mode was not set and both were in)."""
    from .platforms import sdl_library
    windows = ('mingw32', (sdl / 'lib' / 'libSDL2main.a').as_posix(), (sdl / sdl_library()).as_posix(), 'm', 'kernel32', 'user32', 'gdi32', 'winmm',
               'imm32', 'ole32', 'oleaut32', 'version', 'uuid', 'advapi32', 'setupapi', 'shell32', 'dinput8')
    names = ' '.join(f'{old}={new}' for old, new in psxr_engine.SDL2_NAMES.items())
    reference = os.environ.get(psxr_engine.REFERENCE) == '1'
    return '\n'.join((
        'cmake_minimum_required(VERSION 3.24)', f'project({EXE} LANGUAGES C CXX)', 'set(CMAKE_C_STANDARD 11)', 'set(CMAKE_CXX_STANDARD 17)',
        # An image of a disc is read out of the game's own file (native/psxr_machine/psxr_pack.hpp).
        f'add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:SHELL:-include \\"{(project / "window" / "psxr_pack.hpp").as_posix()}\\">")',
        *(['add_compile_definitions(RR_REFERENCE=1)'] if reference else []),
        *(f'set({name} {value} CACHE {kind} "" FORCE)' for name, value, kind in (
            ('PSX_BUILD_MODE', 'quick' if checked else 'release', 'STRING'), ('PSX_REWIND', 'OFF', 'BOOL'), ('PSX_NETPLAY', 'OFF', 'BOOL'), ('PSX_RECOMP_UI', 'OFF', 'BOOL'), ('PSX_ENABLE_VULKAN', 'OFF', 'BOOL'), ('PSX_HD_TEXTURE_LZ4', 'OFF', 'BOOL'),
            ('PSX_SDL_BACKEND', 'SDL2', 'STRING'), ('PSX_SHELLWIN_INTERP', 'ON' if images else 'OFF', 'BOOL'), ('PSX_NATIVE_CPU_SPANS', 'OFF', 'BOOL'),
            *((name, 'OFF' if reference else 'ON', 'BOOL') for name in ('PSX_NATIVE_STATIC_CALLS', 'PSX_NATIVE_TAIL_CHAINS')),
            ('PSXRECOMP_BIOS_STEMS', f'"{";".join([psxr_engine.OPEN_BIOS, *images])}"', 'STRING'),
            *((f'PSXRECOMP_BIOS_{name}_IMAGE', f'"{path.as_posix()}"', 'FILEPATH') for name, path in images.items()), ('PSXRECOMP_BIOS_GENERATED_DIR', f'"{bios.as_posix()}"', 'PATH'),
            ('SDL2_INCLUDE_DIRS', f'"{(sdl / "include" / "SDL2").as_posix()}"', 'STRING'), ('SDL2_LIBRARIES', f'"{";".join(windows)}"', 'STRING'))),
        f'set(PSXRECOMP_ROOT "{engine.as_posix()}")', f'file(GLOB rr_game "{(project / "generated").as_posix()}/{boot}_full_*.c")',
        'include("${PSXRECOMP_ROOT}/runtime/runtime.cmake")',
        f'psxrecomp_add_runtime_target({TARGET}', '    GAME_GENERATED_FULL_C ${rr_game}',
        f'    GAME_GENERATED_DISPATCH_C "{(project / "generated").as_posix()}/{boot}_dispatch.c"', '    DEBUG_PORT 4601',
        f'    WINDOW_TITLE "{EXE}"', '    APP_ICON "none"', f'    DEFAULT_GAME_CONFIG_PATH "{(project / "game.toml").as_posix()}"', f'    EXE_NAME "{EXE}"',
        *([f'    GAME_OVERLAY_STATIC_C "{overlays.as_posix()}"'] if overlays else []),
        '    PRELOADED_MODS_DIR NONE\n    PGXP' + ('\n    TCP_DEBUG_RELEASE DIAG_RINGS_RELEASE' if checked else '') + ')',
        f'set_property(SOURCE "${{PSXRECOMP_ROOT}}/runtime/src/gpu_gl_renderer.c" APPEND PROPERTY COMPILE_DEFINITIONS {names})',
        # The clock of translated code (native/psxr_machine/psxr_translated.h); the checks' builds prove at each charge what it takes for granted.
        f'get_target_property(rr_all {TARGET} SOURCES)', 'set(rr_translated 0)', 'foreach(rr_file IN LISTS rr_all)', '    get_filename_component(rr_folder "${rr_file}" DIRECTORY)',
        '    if(rr_file MATCHES "\\\\.c$" AND (' + ' OR '.join(f'rr_folder STREQUAL "{folder.as_posix()}"' for folder in (
            project / 'generated', bios, *([overlays.parent] if overlays else []))) + ' OR rr_file MATCHES "/psx_execution/"))',
        f'        set_property(SOURCE "${{rr_file}}" APPEND PROPERTY COMPILE_OPTIONS -include "${{PSXRECOMP_ROOT}}/{psxr_engine.TRANSLATED}"' + (' -DRR_CLOCK_CHECKED=1' if checked else '') + ')',
        '        math(EXPR rr_translated "${rr_translated} + 1")', '    endif()', 'endforeach()',
        'message(STATUS "Retro-Recomp: ${rr_translated} files of translated code")',
        # The engine and the translated code are optimised together when they are linked. How many files at once is this PC's matter (`make` gives it), not the game's.
        *([] if reference else ['if(CMAKE_C_COMPILER_ID MATCHES "Clang")', f'    target_compile_options({TARGET} PRIVATE -flto=thin)',
                                f'    target_link_options({TARGET} PRIVATE -flto=thin "-Wl,--thinlto-jobs=${{RR_LINK_JOBS}}")', 'endif()']),
        # The notices travel in the executable, where every machine's game keeps them.
        'if(WIN32)', '    enable_language(RC)', f'    target_sources({TARGET} PRIVATE "{(project / NOTICES_RC).as_posix()}")',
        *([] if checked else [f'    target_sources({TARGET} PRIVATE "{(project / BIOS_RC).as_posix()}")']), 'endif()', ''))


def state_build() -> str:
    """The engine and the settings a game is built with, in sixteen characters: a quick state ends with them (psxr_main.c), and one of another build is
    refused. The engine itself takes such a state without a word, even one that lacks parts of the console (found by the review of 26 December 2026).
    Nothing of one game is in it, nor of one PC as long as both have the portable toolchain, which this core asks for (Microsoft's names another SDL
    library): a state goes on from one conversion of a game to the next. What it does not see is written beside STATE_MARK in psxr_main.c."""
    from . import psxr_window
    here = Path('x')
    settings = [project_cmake(here, here, 'BOOT', here, here, {}, checked=False),
                *(line for line in psxr_window.cmake(here, here, TARGET, checked=False) if line.startswith('set_property'))]
    return hashlib.sha256('\n'.join((psxr_engine.revision(), *settings)).encode('utf-8')).hexdigest()[:16]


# What two games of one disc must share to play a match, beside the disc, the BIOS and the native files (simulation_identity): the code translated from the
# disc, and what the engine is told of the game (`what_it_runs`). Beetle PSX's games have files of other names (systems/psx.py): neither core sees the other's.
COMPUTES = 'computes.txt'
DISC_RECORDS = 'psx_disc_records'
SIMULATION_FILES = ('generated/*.c', 'generated/*.h', 'overlays/overlays_static*.c', COMPUTES)


def what_it_runs(description: str) -> str:
    """The engine, our corrections to it, the settings it is built with, and its description of the game without the title, which a player may write otherwise."""
    return '\n'.join((state_build(), *(line for line in description.splitlines() if not line.startswith('name = ')))) + '\n'


def disc_records(discs: Path) -> str | None:
    """How many of the discs have the record of a protection (.sbi) beside them, and which: '1 (3fa91c2b)', None when none has. With it and without it the game does not
    go the same way, and the disc's own digest does not tell. An option of the identity, so that the room names it (its core's `identity_labels`, machine_cores)."""
    records = [(path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in sorted(discs.glob('*.sbi'))]
    return f'{len(records)} ({hashlib.sha256(json.dumps(records).encode("ascii")).hexdigest()[:8]})' if records else None


def match_identity(project: Path, disc: str, standard: str) -> dict:
    """The record the room compares before a match (simulation_identity), for a game of this core."""
    from . import simulation_identity
    from .machine_cores import option_name
    from .systems import OptionKey, SimulationSource, find_profile

    class Core:
        id, emulated, option_keys = 'psx', '', (*find_profile('psx').option_keys, OptionKey(DISC_RECORDS, kind='choice', changes_run=True))

        @staticmethod
        def simulation_files(_project):
            return tuple(map(SimulationSource, SIMULATION_FILES))
    return simulation_identity.compute(Core, disc, {option_name('psx'): 'psxrecomp', DISC_RECORDS: disc_records(project / 'disc')}, project, standard=standard, unit='psxrecomp')


def translated_files(said: str) -> int:
    """How many files a configuration says it gives the clock of translated code to."""
    found = re.search(r'Retro-Recomp: (\d+) files of translated code', said)
    return int(found[1]) if found else 0


def linked_bioses(said: str) -> set[str]:
    """The BIOS a configuration says it links ('BIOS backends linked: OpenBIOS;SCPH5501')."""
    line = next((line for line in said.splitlines() if 'BIOS backends linked:' in line), '')
    return {name for name in line.partition('linked:')[2].strip().split(';') if name}


def merged_captures(captures: Path, entries=()) -> list[dict]:
    """Every image of the code the observation runs saw in RAM, one record per variant, with the entries the interpreter was asked for.

    The engine forgets which words of a page ran as soon as the game writes to that page, so a program that keeps its variables beside its
    code (the film player of Ridge Racer Type 4) leaves pages without the entry of the code it runs all the time. The run's own report still
    has these entries: `entries`, addresses in RAM. An entry given to the wrong variant costs a translation nobody calls, never a wrong one:
    the game compares the words in RAM with those the code was made from before it calls it."""
    held = {}
    for path in sorted((captures.parent / f'{captures.name}.d').glob('*.json')) or [captures]:
        for row in json.loads(path.read_text(encoding='utf-8')) if path.is_file() else ():
            start, data = int(row['load_addr'], 16), base64.b64decode(row['bytes_b64'])
            ran = {pc: data[pc - start:pc - start + 4] for pc in (int(value, 16) for value in row['executed_pcs'])}
            for other in held.setdefault((start, len(data)), []):
                _, words, bytes_ = other
                if all(bytes_[pc - start:pc - start + 4] == word for pc, word in ran.items()) and all(
                        data[pc - start:pc - start + 4] == word for pc, word in words.items()):
                    words.update(ran)
                    for name in ('dispatch_entry_pcs', 'function_entry_pcs', 'seeds'):
                        other[0][name] = sorted({*other[0].get(name, ()), *row.get(name, ())})
                    for name, values in row.get('dispatch_entry_segments', {}).items():
                        named = other[0].setdefault('dispatch_entry_segments', {})
                        named[name] = sorted({*named.get(name, ()), *values})
                    break
            else:
                held[(start, len(data))].append((dict(row), ran, data))
    rows = []
    for (start, size), variants in sorted(held.items()):
        for row, ran, data in variants:
            for pc in (entry & 0x1FFFFFFF | 0x80000000 for entry in entries):
                if start <= pc <= start + size - 4 and data[pc - start:pc - start + 4] != bytes(4):
                    ran[pc] = data[pc - start:pc - start + 4]
                    for name in ('dispatch_entry_pcs', 'seeds'):
                        row[name] = sorted({*row.get(name, ()), f'0x{pc:08X}'})
                    named = row.setdefault('dispatch_entry_segments', {})
                    named['kseg0'] = sorted({*named.get('kseg0', ()), f'0x{pc:08X}'})
            row['executed_pcs'] = [f'0x{pc:08X}' for pc in sorted(ran)]
            rows.append(row)
    return rows


def overlay_code(engine: Path, tools: Path, project: Path, captures: Path, entries, log: Path, shell: dict | None = None) -> tuple[Path | None, dict]:
    """(the C of the code the routes saw arriving from the disc, what was made): the engine's own tool, given the captures of this
    conversion's runs. `shell`: the BIOS's introduction, translated with them (`shell_record`; None: the free BIOS has none). The game calls that code only while the words in RAM are the ones it was made from; the rest stays interpreted.
    Nothing is compiled on a player's PC. The captures hold the game's own code: they stay in the work folder."""
    from . import psxr_script
    from .core import run
    from .platforms import cmake_target_args
    held = merged_captures(captures, entries)
    facts = {'captured_images': len(held), 'captured_bytes': sum(int(row.get('size') or 0) for row in held)}
    if shell:
        held.append(shell)
        facts['bios_introduction_functions'] = len(shell['function_entry_pcs'])
    if not held:
        return None, facts
    compiler = next((value.split('=', 1)[1] for value in map(str, cmake_target_args()) if value.startswith('-DCMAKE_C_COMPILER=')), 'clang')
    out, given = project / 'overlays', project / 'overlays.json'
    shutil.rmtree(out, ignore_errors=True)          # the tool keeps an earlier result as it is, whatever it is given
    given.write_text(json.dumps(held), encoding='utf-8')
    try:
        run([*psxr_script.command(engine), '--static', '--cps', '--captures', given, '--game-toml',
             project / 'game.toml', '--recompiler', psxr_engine.tool(tools, 'psxrecomp-game'), '--runtime-include', engine / 'runtime' / 'include',
             '--out-dir', out, '--gcc', compiler, *psxr_script.ONE_JOB], cwd=project, log=log, timeout=3600)
    except ConversionError as error:
        facts['images_left_to_the_interpreter'] = psxr_script.left_out(str(error))
        if not facts['images_left_to_the_interpreter']:
            raise
    made = out / 'overlays_static.c'
    parts = sorted(out.glob('overlays_static_*.c'))
    facts['loads_read_too_early'] = read_too_early([made, *parts] if made.is_file() else parts)
    facts['breaks_of_its_own'] = keep_own_breaks([made, *parts] if made.is_file() else parts)
    return (made if made.is_file() and parts else None), {**facts, 'files': len(parts), 'bytes': sum(part.stat().st_size for part in parts)}


class Link:
    """The engine's loopback debug server: how a hidden run is given its input and asked for its counts. It closes the connection after each
    answer, so the questions are few (`POLL`). `clock`: the time a pause of the window does not count. `log`: what this game says; nothing is
    asked before it says there that it listens on `port`, which it holds alone, so another game that has the port never gets our route."""

    def __init__(self, process, port: int, log: Path, clock=time.monotonic, patience: float = 60):
        self.process, self.port, self.count, self.clock, self.log = process, port, 0, clock, log
        end = clock() + patience
        while (said := listens(log, port)) is None:
            stop_when_asked()
            if process.poll() is not None or clock() > end:
                raise ConversionError(f'PSXRecomp: the game stopped before its first frame (exit {process.poll()}).')
            time.sleep(0.1)
        if not said:
            raise ConversionError(f'PSXRecomp: the game could not listen on port {port}; another program may have it. Convert it again.')

    def halted(self) -> str:
        """Why the engine holds the console for good, in its own words (crash_trace.c, psx_fatal_halt); '' while the game plays. It still answers, so the route would wait."""
        found = re.search(r'^FATAL: (.*?) \S+ emulation halted', self.log.read_text(encoding='utf-8', errors='replace'), re.M) if self.log.is_file() else None
        return found[1] if found else ''

    def ask(self, command: str, **fields) -> dict:
        self.count += 1
        data = b''
        try:
            with socket.create_connection(('127.0.0.1', self.port), 60) as sock:
                sock.sendall((json.dumps({'id': self.count, 'cmd': command, **fields}, separators=(',', ':')) + '\n').encode('utf-8'))
                sock.settimeout(1)
                end = self.clock() + 60
                while not data.endswith(b'\n'):
                    try:
                        part = sock.recv(1 << 20)
                    except TimeoutError:
                        stop_when_asked()
                        if self.clock() > end:      # a game the window's Pause holds is not late
                            raise
                        continue
                    if not part:
                        break
                    data += part
        except OSError as error:
            if command == 'quit':
                return {}
            stop_when_asked()                       # Stop killed the game: that is why it no longer answers
            raise ConversionError(f'PSXRecomp: the game stopped during its route (exit {self.process.poll()}; {error}).') from None
        try:
            return json.loads(data) if data.strip() else {}
        except ValueError:
            raise ConversionError(f'PSXRecomp: the game\'s answer to « {command} » was cut (exit {self.process.poll()}).') from None


def listens(log: Path, port: int) -> bool | None:
    """Whether the game of this log listens on `port`, in the engine's own words (debug_server.c); None: it has not said yet."""
    lines = [line for line in log.read_text(encoding='utf-8', errors='replace').splitlines(keepends=True)
             if 'debug server' in line and line.endswith('\n')]
    if any(line.rstrip().endswith(f'LISTENING on 127.0.0.1:{port}') for line in lines):
        return True
    return False if any('FAILED' in line for line in lines) else None


def wait_for_end(process, seconds: float, clock=time.monotonic) -> None:
    """A game asked to end has `seconds` to do it, by a clock that a pause of the window stops."""
    end = clock() + seconds
    while process.poll() is None:
        stop_when_asked()
        if clock() > end:
            raise ConversionError('PSXRecomp: the game did not end when it was asked to.')
        time.sleep(0.02)


def stop_when_asked() -> None:
    from .core import StopRequested, stop_requested
    if stop_requested():
        raise StopRequested('Arrêt demandé.')


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def frame_limit(frames: int) -> dict:
    """The engine's own end of a finite run, far after the route's: a second bound beside `CONVERTER`'s."""
    return {'PSX_RUNTIME_PERF_DIAG': '1', 'PSX_RUNTIME_PERF_DIAG_MS': '600000', 'PSX_BENCH_WINDOW': f'1:{frames}', 'PSX_BENCH_EXIT': '1'}


def read_trace(file: Path) -> dict[int, tuple[str, ...]]:
    """What a console did (psxr_main.c, `trace_frame`), by vertical blank: `TRACE`."""
    rows = [line.split() for line in file.read_text(encoding='ascii').splitlines()] if file.is_file() else []
    return {int(row[0]): tuple(row[1:]) for row in rows if len(row) == 1 + len(TRACE)}


def same_console(checked: dict, played: dict, idle: dict, frames: int) -> dict:
    """The played game against the checked run of the same route, `frames` frames: every line both wrote must be the same, or the conversion
    stops with the first that is not. `idle`: the run without a press ({}: there was none); where it parts from the route, the presses did
    something, so the comparison saw them arrive. Where that is not shown, `the_presses` says why."""
    blanks = [blank for blank in sorted(played) if blank <= frames]
    if not blanks or blanks[-1] + blanks[0] <= frames or any(blank not in checked for blank in blanks):
        raise ConversionError(f'PSXRecomp: the played game and the checked run cannot be compared ({len(checked)} and {len(played)} lines).')
    for blank in blanks:
        if wrong := [name for name, one, other in zip(TRACE, checked[blank], played[blank]) if one != other]:
            raise ConversionError(f'PSXRecomp: the played game is not the checked one by frame {blank} ({", ".join(wrong)}).')
    acted = next((blank for blank in blanks if blank in idle and idle[blank] != checked[blank]), None)
    shown = (f'they changed the run by frame {acted}, the same in both builds' if acted else
             'not shown to act: this route ran the same without them' if idle else
             'not shown to act: no route without a press was played to compare with (the quick scan level plays one route)')
    return {'compared': list(TRACE), 'at_frames': [blanks[0], blanks[-1], len(blanks)], 'the_presses_act_by_frame': acted, 'the_presses': shown}


def parted(interpreted: dict, translated: dict) -> dict:
    """The same route with the code of the disc interpreted, then translated: the frame by which each measure first differs, None when it never does.
    Counted, not asked to be nothing: translated code takes an interrupt at the end of a run of instructions, the interpreter at any instruction."""
    blanks = sorted(interpreted.keys() & translated.keys())
    seen = {'instructions': lambda row: int(row[0]) + int(row[1]), **{name: lambda row, n=n: row[n] for n, name in enumerate(TRACE) if n > 1}}
    return {'compared_up_to_frame': blanks[-1] if blanks else 0,
            'first_difference': {name: next((blank for blank in blanks if value(interpreted[blank]) != value(translated[blank])), None) for name, value in seen.items()}}


def advance(link, now: int, target: int, clock=time.monotonic, patience: float = 600) -> None:
    """The game, held at frame `now`, plays on to frame `target` and is held there: what is asked of it then does not depend on the PC's pace, so two conversions
    of a game ask the same. The engine leaves a long step unanswered (the window's Pause, a very slow PC) and the game still stops at its frame."""
    from . import core_budget
    end = clock() + patience
    with core_budget.parked():
        link.ask('step', frames=target - now, wait=True)
    while (at := int(link.ask('frame').get('frame', 0))) != target:
        stop_when_asked()
        if why := link.halted():
            raise ConversionError(f'PSXRecomp: the engine stopped the game at frame {at} ({why}).')
        if at > target or clock() > end:
            raise ConversionError(f'PSXRecomp: the game is at frame {at}, it was to stop at frame {target}.')
        time.sleep(POLL)


def run_route(executable: Path, project: Path, bios: Path, folder: Path, frames: int, script: str, skipped: int, *, every: int = 0,
              observed: bool = False, environment: dict | None = None, sheet: str = '') -> dict:
    """One hidden, silent, unhurried run of `frames` frames: its counts, its pictures every `every` frames, its sound.
    It plays from one fixed frame to the next and ends at frame `frames`. `observed`: the code in RAM is written down every second as well, not at the end alone. `environment`: the
    engine's own switches for this run. `sheet`: the disc the console starts on, when it is not the first."""
    from . import core_budget
    from .core import StopRequested, core_process

    def clock():
        return time.monotonic() - core_budget.paused_seconds()
    folder.mkdir(parents=True, exist_ok=True)
    port = free_port()
    environment = {**os.environ, **QUIET, **frame_limit(2 * frames + 3600), CONVERTER: str(os.getpid()), 'PSX_HEADLESS': '1', 'PSX_DEBUG_SERVER': '1',
                   'PSX_X_DEBUG_PAUSE': HELD, 'RR_PSXR_TRACE': str((folder / 'trace.txt').resolve()), 'PSX_INTERNAL_RESOLUTION': INTERNAL_RESOLUTION,
                   **NO_SAMPLER, **(environment or {})}
    first, segments = route_segments(script, frames, skipped)
    if len(segments) >= STEP_LIMIT:
        raise ConversionError('PSXRecomp: the route has more presses than the engine takes.')
    started = clock()
    pictures = []
    with open(folder / 'run.log', 'wb') as log:
        process = subprocess.Popen([str(executable), '--no-launcher', '--headless', '--game', str(project / 'game.toml'), '--bios', str(bios),
                                    '--renderer', 'software', '--debug-port', str(port),
                                    *(['--disc', str(project / 'disc' / sheet)] if sheet else [])], cwd=folder, env=environment, stdout=log, stderr=log,
                                   creationflags=HIDDEN)
        core_process(process)                       # the window's Stop kills it, its Pause holds it
        try:
            link = Link(process, port, folder / 'run.log', clock)
            now = int(link.ask('pause').get('frame', 0))            # held since its first frame (HELD): it is given its route there
            if now >= STEP_FRAMES:
                raise ConversionError(f'PSXRecomp: the game did not wait for its route (frame {now}).')
            for held, word in segments:
                answer = link.ask('input_route_append', frames=held, buttons=word)
                if not answer.get('ok'):
                    raise ConversionError(f'PSXRecomp: the route was refused ({answer.get("err") or answer}).')
            if segments:
                if now >= first:
                    raise ConversionError(f'PSXRecomp: the route came too late (frame {now}, its first press is at {first}).')
                link.ask('input_route_start', at_frame=first)
            while now < frames:
                target = min(frames, now - now % STEP_FRAMES + STEP_FRAMES, *([now - now % every + every] if every else []))
                advance(link, now, target, clock)
                now = target
                if every and not now % every:
                    picture = folder / f'frame-{now:06d}.png'
                    if link.ask('screenshot', path=picture.resolve().as_posix()).get('ok'):
                        pictures.append(now)
                if observed and not now % CAPTURE_FRAMES:
                    link.ask('overlay_capture_dump')
                if clock() - started > 60 + frames:        # a frame a second: far below any machine this runs on
                    raise ConversionError(f'PSXRecomp: the route did not end (frame {now} of {frames}).')
                stop_when_asked()
            sound = link.ask('audio_wav', path=(folder / 'sound.wav').resolve().as_posix(), tap=0)
            link.ask('quit')
            wait_for_end(process, 60, clock)
        except ConversionError as error:
            if not isinstance(error, StopRequested):
                refuse_own_break(folder)        # why the game stopped, when that is why
            raise
        finally:
            try:
                if process.poll() is None:
                    process.kill()
                    process.wait(10)
            finally:
                core_process(process, add=False)
    try:
        report = json.loads((folder / 'psx_last_run_report.json').read_text(encoding='utf-8'))
        share = report['native_share']
    except (OSError, ValueError, KeyError) as error:
        raise ConversionError(f'PSXRecomp: the game left no report of its route (exit {process.poll()}; {error}).') from None
    refuse_own_break(folder)
    said = (folder / 'run.log').read_text(encoding='utf-8', errors='replace')
    used = next((line.rsplit('image=', 1)[1].strip() for line in said.splitlines() if 'bios_backend=' in line and 'image=' in line), None)
    detail = report.get('interp_detail', {}).get('per_address', {})
    places = detail.get('by_place', {})
    return {'frames': int(report['frame']), 'bios_run': used, 'native_entries': share['native_instructions'], 'interpreted_opcodes': share['interpreted_instructions'],
            'interpreter_percent': round(share['interpreted_percent'], 4), 'interpreted_dispatches_by_place': {k: v.get('hits') for k, v in places.items()},
            'breaks_given_to_its_own_handler': int((report.get('break_guest_vector') or {}).get('count') or 0),        # translated or interpreted: the engine counts each that enters it, answered or not (psxr_break.h)
            'interpreted_entries': [int(row['pc'], 16) for row in detail.get('hottest', ()) if row.get('place') == 'overlay'],
            'pictures': pictures, 'sound_samples': int(sound.get('frames') or 0), 'seconds': round(clock() - started, 2)}


def hidden_game(executable: Path, folder: Path, option: str, answer: str, frames: int, timeout: int, *more: str, **environment):
    """The played game as a player starts it, `frames` frames in our own window, hidden, silent and unhurried: (how it ended, what it wrote for
    `option` in the file `answer` of `folder`)."""
    from .core import run_process
    own = folder / executable.name                  # its data folder is beside it: never a player's, never the last run's
    try:
        own.unlink(missing_ok=True)
        os.link(executable, own)                    # it holds its discs: hundreds of megabytes
    except OSError:                                 # a file system without links
        shutil.copyfile(executable, own)
    quiet = {name: value for name, value in {**os.environ, **QUIET}.items() if name != 'SDL_VIDEODRIVER' and not name.startswith('RR_PSXR_')}     # the kit hides a real window; SDL's dummy has no renderer. RR_PSXR_FILES of this shell would hide the pack
    try:
        with open(folder / 'run.log', 'wb') as log:
            done = run_process([str(own), option, str(folder / answer), *more], cwd=folder, timeout=timeout, stdout=log, stderr=log, creationflags=HIDDEN,
                        env={**quiet, CONVERTER: str(os.getpid()), 'RETRORECOMP_HOST_TEST_FRAMES': str(frames - 1), 'RETRORECOMP_HOST_TEST_UNPACED': '1',
                             'RETRORECOMP_NO_RESUME': '1', 'RR_PSXR_GUN_ROUTE': '1', **environment})
        refuse_own_break(folder)
        return done, (folder / answer).read_text(encoding='utf-8')
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise ConversionError(f'PSXRecomp: the game did not play in our window ({error}).') from None
    finally:
        try:
            own.unlink(missing_ok=True)
        except OSError:                             # still held by Windows or an antivirus: the next trial clears the folder
            pass


def run_window(executable: Path, folder: Path, frames: int, script: str, skipped: int, files: dict | None = None) -> dict:
    """A route in the played game (`hidden_game`), from the game as the checked runs do, without the BIOS's introduction: what it counted. `trace.txt` in
    `folder` is what `same_console` compares with the checked run's."""
    folder.mkdir(parents=True, exist_ok=True)
    first, segments = route_segments(script, frames, skipped)
    lines, at = ['# frame, player, pad word'], first
    for held, word in segments:
        lines.append(f'{at} 1 0x{~word & 0xFFFF:04X}')
        at += held
    (folder / 'input.txt').write_text('\n'.join(lines) + '\n', encoding='ascii')
    done, said = hidden_game(executable, folder, '--report', 'report.json', frames, 60 + frames, RETRORECOMP_HOST_TEST_INPUT=str(folder / 'input.txt'),
                             RR_PSXR_TRACE=str((folder / 'trace.txt').resolve()), RR_PSXR_AT_THE_GAME='1', **(files or {}))
    try:
        row = json.loads(said)
    except ValueError as error:
        raise ConversionError(f'PSXRecomp: the game did not play in our window ({error}).') from None
    if row['frames'] != frames or row['card_notice'] or done.returncode:
        raise ConversionError(f'PSXRecomp: the game did not play its {frames} frames in our window with a memory card (exit {done.returncode}, {row}).')
    if abs(3 * row['shown_width'] - 4 * row['height']) > 6:
        raise ConversionError(f'PSXRecomp: the picture is not shown at 4:3 ({row}).')
    return row


def disc_check(executable: Path, folder: Path, disc: int, files: dict | None = None) -> dict:
    """Change disc in the played game (psxr_main.c, --disc-check): its key posted, once for each disc on the way to `disc`, in the first seconds of the
    game. That disc must end in the drive, or the game could not be finished: what the game does with it is the game's."""
    folder.mkdir(parents=True, exist_ok=True)
    done, said = hidden_game(executable, folder, '--disc-check', 'change.json', 3000, 300, str(disc), RR_PSXR_AT_THE_GAME='1', **(files or {}))
    try:
        row = json.loads(said)
    except ValueError:
        row = {}
    if done.returncode or row.get('disc') != disc:
        raise ConversionError(f'PSXRecomp: disc {disc} is not in the drive after a disc change ({row.get("disc") or "the game stopped"}, exit {done.returncode}); '
                              'the game could not be finished.')
    return row


STATE_FRAMES = 300              # psxr_main.c's
STATE_LATER = 200
GUN_SHOTS = 7                    # of a light gun: psxr_gun.inc, gun_check
CONTROLS = 17                   # of each of the two pads: its sixteen buttons and Analog (native/psx_controls.h)


def input_check(executable: Path, folder: Path, files: dict | None = None, guns: int = 0) -> dict:
    """The played game given each default key of both pads as Windows gives it to a window: each must reach its own button of the pad the engine
    reads, and Analog's change that pad's mode (psxr_main.c, --input-check). The routes cannot see that: a script gives them the pad's word. A key
    whose place on this keyboard is not known is skipped and counted. `guns`: the ports that hold a light gun, whose three buttons, aim and shot off the screen are
    asked of the port itself instead. The report's `input_check`."""
    wanted = (2 - guns) * CONTROLS + guns * GUN_SHOTS
    folder.mkdir(parents=True, exist_ok=True)
    done, said = hidden_game(executable, folder, '--input-check', 'keys.txt', 2 * CONTROLS + 7300, 300, **(files or {}))          # it ends itself; at most two waits of 3,600 frames for Analog
    try:
        rows = [json.loads(line) for line in said.splitlines()]
        wrong = [f'player {row["player"]} {row["action"]}' for row in rows if not row['ok']]
    except (KeyError, TypeError, ValueError):
        rows, wrong = [], []
    if done.returncode or wrong or len(rows) != wanted:
        raise ConversionError(f'PSXRecomp: a key does not reach its button of the pad ({", ".join(wrong) or f"{len(rows)} controls answered"}, '
                              f'exit {done.returncode}).')
    return {'checked': len(rows), 'with_a_key': sum(bool(row.get('key')) and not row['skipped'] for row in rows), 'skipped': sum(row.get('skipped', False) for row in rows), 'failed': 0,
            'mode_locked_by_the_game': any(row.get('mode_locked_by_the_game') for row in rows), **({'of_a_light_gun': guns * GUN_SHOTS} if guns else {}), 'focus_checked': False, 'how': 'a key message to the hidden window, read in the engine'}


# The console's parts a check of the quick states must have seen, all of them (psxr_main.c, state_parts): the two memories, and by the engine's own numbers
# (boot_state.h, BS_SEC_*) what its snapshot holds at the pin. A pin that loses one stops the conversions; one more is compared too.
STATE_PARTS = {
    'RAM': 'main memory', 'VRAM': 'video memory', '1': 'processor and GTE', '3': 'small memory of the processor', '4': 'interrupts', '5': 'timers', '6': 'clock',
    '7': 'picture chip', '9': 'sound chip', 'a': 'sound memory', 'b': 'disc drive', 'c': 'DMA', 'd': 'pads and memory card port', 'e': 'pages of code written by the game',
    'f': 'film decoder', '10': 'instruction cache', '12': 'game started', '14': 'waits of the processor', '15': 'disc sound on its way', '17': 'instruction in hand',
    '18': 'return task of the scheduler', '1a': 'memory control registers', '1f': 'timing of the interrupts'}
NOT_COMPARED = ('the sound that comes out',)          # what the check cannot see


def state_check(executable: Path, folder: Path, route_input: Path, at: int, files: dict | None = None) -> dict:
    """Quick states of the played game (psxr_main.c, --state-check): F8 at frame `at` of the route, F9 twice in the same run, then F9 in another
    process whose game is STATE_LATER frames further. Two things are asked of every load: at the instant the console is back, before one instruction
    runs, each part of it is the one that was saved; and the STATE_FRAMES frames that follow are those of the console that went on after F8, RAM and
    picture. A console that stands still is no answer. What is not compared: NOT_COMPARED, but for what a frame then shows of it.
    The game starts as a player's, through the BIOS's introduction, so the route's presses fall on earlier screens than in the routes."""
    folder.mkdir(parents=True, exist_ok=True)
    own = folder / 'input.txt'
    shutil.copyfile(route_input, own)
    pressed = max((int(line.split()[0]) for line in own.read_text(encoding='ascii').splitlines() if line[:1].isdigit()), default=0)
    if pressed >= at:                                   # a press between F8 and F9 is not given again after the load
        raise ConversionError(f'PSXRecomp: quick states cannot be checked at frame {at}: the route still presses at frame {pressed}.')
    runs, saved, restored, played = {}, {}, [], None
    for process, answer in enumerate(('first.txt', 'second.txt'), start=1):
        start = at + (process - 1) * STATE_LATER
        done, said = hidden_game(executable, folder, '--state-check', answer, start + 4 * STATE_FRAMES, 60 + start + 4 * STATE_FRAMES, str(start),
                                 RETRORECOMP_HOST_TEST_INPUT=str(own), **(files or {}))
        for line in said.splitlines():
            run, _, rest = line.partition(' ')
            part, _, value = rest.partition(' ')
            if run == 'played':                         # by the first process, before its first load
                played = [int(value) for value in rest.split()]
            elif run == 'saved':
                if process == 1:
                    saved.setdefault(part, value)       # the first one is the state's: another is taken before each load, and thrown away
            elif run == 'restored':
                restored += [{}] if part == 'RAM' or not restored else []
                restored[-1][part] = value
            else:
                runs.setdefault((process, run), []).append(rest)
        if done.returncode:
            raise ConversionError(f'PSXRecomp: the game did not end its check of the quick states (exit {done.returncode}).')
        entered_at(folder, ', in the game a player opens')
    wanted = [(1, '0'), (1, '1'), (1, '2'), (2, '2')]
    if not played or sorted(runs) != wanted or any(len(runs[key]) != STATE_FRAMES for key in wanted) or len(restored) != 3 or not set(STATE_PARTS) <= set(saved):
        raise ConversionError(f'PSXRecomp: the quick states were not all saved and loaded ({ {key: len(rows) for key, rows in runs.items()} }, '
                              f'{len(restored)} loads, {len(saved)} parts, not given: {sorted(set(STATE_PARTS) - set(saved))}).')
    memories, pictures = ({row.split()[n] for row in runs[1, '0']} for n in (1, 2))
    if len(memories) == 1:
        raise ConversionError(f'PSXRecomp: the quick states were not checked: the console stood still for {STATE_FRAMES} frames, its RAM never changed.')
    names = [f'process {process}, load {run}' for process, run in wanted[1:]]
    other = {name: sorted(part for part in saved | parts if saved.get(part) != parts.get(part)) for name, parts in zip(names, restored)}
    if any(other.values()):
        raise ConversionError(f'PSXRecomp: a quick state does not bring back the console that was saved ({other}: the parts that differ).')
    apart = {name: next((n for n, (a, b) in enumerate(zip(runs[1, '0'], runs[key]), start=1) if a != b), None) for name, key in zip(names, wanted[1:])}
    if any(apart.values()):
        raise ConversionError(f'PSXRecomp: after a quick state the game does not go on as the console that was saved ({apart}: the first frame that differs).')
    return {'saved_at_frame': at, 'parts_compared_at_the_load': len(saved), 'frames_compared': STATE_FRAMES, 'loads': len(restored), 'another_process': True,
            'compared': ['RAM', 'picture'], 'with_the_run_that_went_on': True, 'same': True, 'different_pictures': len(pictures), 'not_compared': list(NOT_COMPARED),
            'player_start': {**ran(*played), 'and_further': {**ran(*last_run(folder)), 'loads_in_it': 1}}}


def ran(frames: int, native: int, interpreted: int) -> dict:
    return {'frames': frames, 'native_entries': native, 'interpreted_opcodes': interpreted, 'interpreter_percent': round(100 * interpreted / max(1, native + interpreted), 4)}


def last_run(folder: Path) -> tuple[int, int, int]:
    """The engine's own count of the last run of the played game in `folder`: its frames, and the instructions translated and interpreted."""
    try:
        said = json.loads(next(folder.glob('datas/psxrecomp/*/engine/psx_last_run_report.json')).read_text(encoding='utf-8'))
        return int(said['frame']), said['native_share']['native_instructions'], said['native_share']['interpreted_instructions']
    except (StopIteration, OSError, ValueError, KeyError) as error:
        raise ConversionError(f'PSXRecomp: the game left no report of its last run ({error}).') from None


def entered_at(folder: Path, where: str) -> int:
    """The frame a run entered the game at, after the introduction of the BIOS, from what the engine said in `run.log`; an error when it never did."""
    said = (folder / 'run.log').read_text(encoding='utf-8', errors='replace')
    line = next((line for line in said.splitlines() if 'bios phase:' in line), '')
    facts = dict(part.split('=', 1) for part in line.partition('bios phase:')[2].split() if '=' in part)
    if facts.get('end') != 'game_entry':
        raise ConversionError(f'PSXRecomp: the game was not reached through the introduction of the BIOS{where} (frame {facts.get("frame")}).')
    return int(facts['frame'])


def introduction(folder: Path, row: dict) -> dict:
    """What a start through the BIOS's own introduction did: the frame the game was entered at and what the interpreter ran, counted apart from
    the routes. The BIOS's shell is translated from the player's own image (`shell_record`; interpreted until 26 December 2026). A start that never reaches the game is an
    error (until 22 December 2026 the SCPH-5501 and SCPH-5502 stopped here: `psxr_engine.FIXES`)."""
    entered = entered_at(folder, f' {row["bios_run"]}')
    return {'bios_run': row['bios_run'], 'game_entered_at_frame': entered, 'frames': row['frames'], 'pictures': row['pictures'],
            'native_entries': row['native_entries'], 'interpreted_opcodes': row['interpreted_opcodes']}


def trial(path: Path, *, title=None, psx_bios=None, frames: int = 3600, scan_level=None, every: int = 0, presentation: dict | None = None, emit=print) -> dict:
    """The disc translated, built and played on this core. Returns what was measured, also written as `psxr-report.json` in the work folder. `presentation`: where
    the game's cover comes from (psxr_report.dress), None for a game without one."""
    from . import psx as psx_input, psx_pack, psxr_report, psxr_window
    from . import timings as stages
    from .delivery_evidence import require_moving_picture
    from .conversion_common import resolve_scan_level, write_if_changed
    from .core import executable_name, run, toolchain
    from .library import entry_lock
    from .paths import ROOT
    from .platforms import build_executable, build_jobs, sdl_install
    from .psx_conversion import BOOT_FRAMES, disc_routes, routes
    if reason := psxr_engine.unavailable():
        raise ConversionError(reason)
    began = time.perf_counter()
    item = psx_input.read_input(Path(path))
    title = title or item.title
    video_mode = psx_input.video_mode(item.path)
    bios = psx_input.bios_for(item, psx_bios)
    name = psxr_engine.bios_profile(bios)
    engine, tools = psxr_engine.tools(emit)
    code = psxr_engine.bios_code(engine, tools, bios, emit)
    project = ROOT / '.build' / 'psxr' / item.sha256[:12]
    timings, phase = {}, time.perf_counter()

    def lap(label):
        nonlocal phase
        now = time.perf_counter()
        timings[label] = round(now - phase, 3)
        phase = now
    with entry_lock(project, timeout=3600):
        sheets = write_discs(item.path, project / 'disc')
        boot, exe = boot_program(item.path)
        write_if_changed(project / boot, exe)
        seeds = jal_seeds(exe)
        write_if_changed(project / 'seeds.txt', ''.join(f'0x{seed:08X}\n' for seed in seeds).encode('ascii'))
        config = game_config(project, item, title, boot, exe, sheets, engine / 'bios' / f'{name}.toml')
        write_if_changed(project / 'game.toml', config.encode('utf-8'))
        lap('disc')
        emit(f'PlayStation (PSXRecomp): translating {boot} to C ({len(seeds)} starting points, none written by hand).')
        shutil.rmtree(project / 'generated', ignore_errors=True)
        log = project / 'build.log'
        log.unlink(missing_ok=True)
        said = run([psxr_engine.tool(tools, 'psxrecomp-game'), '--config', project / 'game.toml'], cwd=engine, log=log, timeout=1200)
        sources = sorted((project / 'generated').glob(f'{boot}_full_*.c'))
        generated = {'breaks_of_its_own': keep_own_breaks(sources), 'files': len(sources), 'bytes': sum(source.stat().st_size for source in sources), **translated(said, sources)}
        lap('translation')
        images = {} if name == psxr_engine.OPEN_BIOS else {name: bios.path}
        cmake, generator = toolchain()
        captures = project / 'captures' / 'overlay_captures.json'
        executable, program = build_executable(project / 'build', EXE), build_executable(project / 'played' / 'build', EXE)     # of the checks, of the player
        game = project / 'played' / executable_name(title)          # the player's program with its discs after it: the one file

        write_if_changed(project / 'notices.txt', psxr_engine.notices(engine).encode('utf-8'))
        write_if_changed(project / NOTICES_RC, f'{psxr_engine.NOTICE_RESOURCE} RCDATA "{(project / "notices.txt").as_posix()}"\n'.encode('utf-8'))

        sdl, image = sdl_install(), bios.path if bios else engine / 'bios' / 'openbios.bin'
        described = game_config(None, item, title, boot, exe, sheets, None)
        write_if_changed(project / COMPUTES, what_it_runs(described).encode('utf-8'))
        window = psxr_window.stage(project, title=title, identity=item.sha256, description=described, sheets=sheets, guns=guns_of(item.serial)[0], gun_choice=guns_of(item.serial)[1])
        dressed = psxr_report.dress(project, title=title, filename=game.name, identity=item.sha256, video_mode=video_mode, presentation=presentation)
        (project / BIOS_RC).write_bytes((f'#pragma code_page(65001)\n{BIOS_RESOURCE} RCDATA "{image.as_posix()}"\n' + psxr_report.resource_lines(project)).encode('utf-8'))     # always written: the build does not see what it includes

        def make(overlays=None, checked=True):
            made = executable if checked else program
            build, source = made.parent, made.parent.parent
            source.mkdir(exist_ok=True)
            text = project_cmake(engine, project, boot, sdl, code, images, overlays, checked=checked) + '\n'.join(
                psxr_window.cmake(window, sdl, TARGET, checked=checked)) + '\n'
            write_if_changed(source / 'CMakeLists.txt', text.encode('utf-8'))
            said = run([cmake, '-S', source, '-B', build, '-G', generator, *psxr_engine.cmake_values(psxr_engine.cache()), f'-DRR_LINK_JOBS={build_jobs()}'], log=log, timeout=1200)
            if linked_bioses(said) != {psxr_engine.OPEN_BIOS, *images}:
                raise ConversionError(f'PSXRecomp: the build left out the BIOS {name}.')
            if translated_files(said) <= len(sources):      # the game's own, its dispatcher and the BIOS's at the least
                raise ConversionError('PSXRecomp: the build does not find the files of translated code.')
            psxr_engine.check_link_inputs(build / 'build.ninja', made.name)
            if not checked:
                psxr_engine.check_player_build(build / 'build.ninja')
            with stages.phase('compile'):
                psxr_engine.build_target(cmake, build, TARGET, log=log, timeout=7200)
        emit(f'PlayStation (PSXRecomp): building the game ({generated["bytes"] >> 20} MB of C, most of it switched off).')
        make()
        lap('build')
        skipped = SKIPPED_INTRODUCTION
        plan = routes(item.sha256, frames=max(BOOT_FRAMES + 600, min(int(frames or 3600), 20000)), level=resolve_scan_level(scan_level))
        others = disc_routes(item.discs, plan) if len(item.discs) > 1 else []       # as the other core: each disc after the first, started by Restart

        def play(kind):
            rows = []
            for label, count, script in [*plan, *others]:
                emit(f'PlayStation (PSXRecomp): {kind}, route {label} ({count - skipped} frames), hidden.')
                folder = project / kind / label
                shutil.rmtree(folder, ignore_errors=True)
                shutil.rmtree(project / 'cards', ignore_errors=True)        # every run starts with a new memory card, as a new player does
                with stages.phase('reference_runs'):
                    row = run_route(executable, project, image, folder, count - skipped, script, skipped, every=every if kind == 'routes' else 0,
                                    observed=kind == 'observation', sheet=sheets[int(label.partition('-')[2]) - 1] if label.startswith('disc-') else '', environment={'PSX_OVERLAY_CAPTURES': str(captures if kind == 'observation' else folder / 'left.json')})
                if (row['bios_run'] or '').replace('-', '').casefold() != name.casefold():
                    raise ConversionError(f'PSXRecomp: the game ran on the BIOS {row["bios_run"]}, not on {name}.')
                rows.append({'name': label, 'route_frames': count, **row})
            return rows
        # The first runs show which code arrives from the disc; the game is linked again with that code translated, and played again.
        shutil.rmtree(captures.parent, ignore_errors=True)
        captures.parent.mkdir(parents=True, exist_ok=True)
        observed = play('observation')
        lap('observation')
        overlays, seen = overlay_code(engine, tools, project, captures, {pc for row in observed for pc in row['interpreted_entries']}, log,
                                      shell_record(bios.path.read_bytes()) if images else None)
        if early := sorted({*generated.get('loads_read_too_early', ()), *seen.get('loads_read_too_early', ())}):
            emit(f'PlayStation (PSXRecomp): in {len(early)} places the translated code, or data that looks like code, gives the next instruction a value the console would give it later: '
                 f'{", ".join(early[:12])}{"..." if len(early) > 12 else ""}.')
        if left := seen.get('images_left_to_the_interpreter'):
            emit(f'PlayStation (PSXRecomp): {left} of the {seen["captured_images"] + bool(images)} images of code could not be translated; that code is interpreted, and counted.')
        if overlays:
            emit(f'PlayStation (PSXRecomp): linking the code that arrived from the disc ({seen["captured_images"]} images)'
                 + (' and the introduction of the BIOS.' if images else '.'))
            make(overlays)
        lap('overlays')
        rows = play('routes')
        for row in rows:
            row['against_the_interpreter'] = parted(*(read_trace(project / kind / row['name'] / 'trace.txt') for kind in ('observation', 'routes')))
        lap('routes')
        emit('PlayStation (PSXRecomp): the start through the introduction of the BIOS, hidden.')
        folder = project / 'introduction'
        shutil.rmtree(folder, ignore_errors=True)
        started = introduction(folder, run_route(executable, project, image, folder, INTRODUCTION_FRAMES, plan[0][2], 0, every=every,
                                                 environment={'PSX_BIOS_HLE': '0'}))
        lap('introduction')
        emit('PlayStation (PSXRecomp): building the game a player opens (the same code, without the diagnostics of the checks).')
        make(overlays, checked=False)
        psx_pack.write_embedded(item.path, program, game)
        if game.stat().st_size >= LARGEST:
            raise ConversionError(f'PSXRecomp: the game with its {len(sheets)} discs would be {game.stat().st_size >> 20} MB, and Windows starts no program of 4 GB or more.')
        lap('played_build')
        emit('PlayStation (PSXRecomp): that game in our window, hidden, against the checked run.')
        folder = project / 'window-run'
        shutil.rmtree(folder, ignore_errors=True)
        idle = next((project / 'routes' / name / 'trace.txt' for name, count, presses in plan if not route_segments(presses, count - skipped, skipped)[1]), None)
        finished, digests = {}, {}
        for label, count, script in plan:
            with stages.phase('native_runs'):
                row = finished[label] = run_window(game, folder / label, count - skipped, script, skipped)
            checked = read_trace(project / 'routes' / label / 'trace.txt')
            row['same_console'] = same_console(checked, read_trace(folder / label / 'trace.txt'), read_trace(idle) if idle else {}, count - skipped)
            digests[label] = checked[max(checked)]
        refuse_nothing_shown(1, finished)
        for label, row in finished.items():
            require_moving_picture({'distinct_pictures': row['picture_changes'] + 1}, lambda: ConversionError(
                f'PSXRecomp: the picture never changed during the route {label}; the game is stuck.'))
        emit(f'PlayStation (PSXRecomp): the game in our window did what the checked runs did; the presses: {row["same_console"]["the_presses"]}.')
        changes = []
        for label, count, script in others:
            disc = int(label.partition('-')[2])
            emit(f'PlayStation (PSXRecomp): Change disc to disc {disc}, then a start on it as Restart does, in our window, hidden.')
            for folder in (project / 'change' / label, project / 'window-run' / label):
                shutil.rmtree(folder, ignore_errors=True)
            changed = disc_check(game, project / 'change' / label, disc)
            row = run_window(game, folder, count - skipped, script, skipped, {'RR_PSXR_DISC': str(disc)})
            if row['disc'] != disc:
                raise ConversionError(f'PSXRecomp: the game started on disc {row["disc"]} after a change to disc {disc}.')
            refuse_nothing_shown(disc, {label: row})
            checked = read_trace(project / 'routes' / label / 'trace.txt')
            compared = same_console(checked, read_trace(folder / 'trace.txt'), {}, count - skipped)
            finished[label], digests[label] = row, checked[max(checked)]
            changes.append({**changed, 'started_on_it': True, 'the_checked_run': {name: compared[name] for name in ('compared', 'at_frames')},
                            'native_entries': row['native_entries'], 'interpreted_opcodes': row['interpreted_opcodes'], 'route': label})
        folder = project / 'keys'
        shutil.rmtree(folder, ignore_errors=True)
        keys = input_check(game, folder, guns=sum(guns_of(item.serial)[0]))
        emit(f'PlayStation (PSXRecomp): {keys["with_a_key"]} keys pressed in our window, each reached its button of the pad'
             + (f'; {keys["of_a_light_gun"]} answers of the light gun read in its port' if 'of_a_light_gun' in keys else '')
             + (f'; {keys["skipped"]} not checked, their place on this keyboard is not known.' if keys['skipped'] else '.'))
        lap('window')
        emit('PlayStation (PSXRecomp): quick states in our window, hidden: saved, loaded twice, then loaded by another start of the game.')
        folder = project / 'states'
        shutil.rmtree(folder, ignore_errors=True)
        with stages.phase('state_checks'):
            states = state_check(game, folder, project / 'window-run' / plan[-1][0] / 'input.txt', plan[-1][1] - skipped)      # when that route has pressed all
        lap('states')
    for row in rows:
        row['finished_game'] = finished[row['name']]
    rows = psxr_report.final_checks(rows, digests, {label: script for label, _, script in [*plan, *others]})
    report = {
        'tool': 'Retro-Recomp', 'version': __version__, 'system': {'id': 'psx', 'name': 'Sony PlayStation'}, 'core': 'psxrecomp', 'rom': {'sha256': item.sha256},
        'simulation_identity': match_identity(project, item.sha256, video_mode), 'engine_revision': psxr_engine.PSXRECOMP_REV, 'engine_with_our_corrections': psxr_engine.revision(), 'title': title,
        'serial': item.serial, 'identity': item.sha256, 'bios': bios.metadata() if bios else {'model': 'OpenBIOS', 'free': True}, 'video_mode': video_mode,
        'boot_program': {'name': boot, 'bytes': len(exe), 'starting_points': len(seeds)}, 'translation': generated, 'overlays': seen,
        'executable': game.name, 'build_executable': str(game), 'executable_bytes': game.stat().st_size, 'program_bytes': program.stat().st_size, 'holds': HOLDS if bios else HOLDS_FREE, 'checked_executable': str(executable), 'final_checks': rows, 'before_the_overlays': observed,
        'counter_unit': 'retired instructions', 'phases_seconds': timings, 'wall_seconds': round(time.perf_counter() - began, 1),
        # Five measures, never one figure. The first is the only one measured here: the counts above are of the CPU's instructions alone.
        'measures': {
            'native_code': 'counted on these routes: instructions of the R3000A run by translated code; the GTE runs as called functions',
            'emulated_devices': ['GPU', 'SPU', 'CD-ROM', 'MDEC', 'DMA', 'timers', 'pads and memory cards'],
            'cpu_fidelity': 'not compared with a reference', 'hardware_fidelity': 'not compared with a reference',
            'gameplay': 'not validated', 'physical_latency_ms': None},
        'known_hardware_differences': list(HARDWARE_DIFFERENCES),
        'compared_with_a_reference': False, 'cpu_fidelity_validated': False, 'hardware_fidelity': 'not measured', 'full_game_validated': False,
        'latency_ms': None, 'introduction': started, 'player_start': states.pop('player_start'), 'input_check': keys, 'quick_states': states, 'sheets': len(sheets), 'build_directory': str(project), 'disc_changes': changes, 'bios_file': str(image), 'routes_start': f'introduction skipped ({skipped} frames), on the services of the engine, not those of the BIOS'}
    (project / 'psxr-report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    for row in rows:
        emit(f'PlayStation (PSXRecomp): {row["name"]}: {row["native_entries"]:,} native instructions, {row["interpreted_opcodes"]:,} interpreted '
             f'({row["interpreter_percent"]} %), counted.')
    for row, how in ((report['player_start'], 'frames with the introduction'), (report['player_start']['and_further'], 'frames, a quick state loaded in them')):
        emit(f'PlayStation (PSXRecomp): a start as a player makes it, {row["frames"]} {how}: {row["native_entries"]:,} native instructions, '
             f'{row["interpreted_opcodes"]:,} interpreted ({row["interpreter_percent"]} %), counted.')
    emit(f'PlayStation (PSXRecomp): {report["holds"]}')
    return {**report, 'report': str(project / 'psxr-report.json'), 'dressed': dressed, 'game': game}


# Said by the report, the log, docs/PLAYSTATION.md and the notices in the game (licenses/psxrecomp-game.md).
HOLDS = ("The game's file holds the player's own disc and BIOS, and the folder datas/psxrecomp beside it a copy of the BIOS (bios.bin): neither is to be shared.")
HOLDS_FREE = "The game's file holds the player's own disc: it is not to be shared. Its BIOS is the free OpenBIOS."


# What this core's console is known to do otherwise, declared in every report and in docs/PLAYSTATION.md. Seen against Beetle PSX or read in the
# engine's source; neither core was measured against a console, so the list is what is known and not all there is.
HARDWARE_DIFFERENCES = (
    'A PAL frame gives 49.75 frames a second whatever the picture, where a console gives 50.00 when it is interlaced: what such a game counts in '
    'frames goes 0.5 % slow; the CPU and the pitch of the sound do not.',
    'Loads from the disc end sooner than in Beetle PSX (the title of WipEout 2097 after its film: 5 seconds here, 8 there); how long a console takes was not measured.',
    'The sound is louder than in Beetle PSX, which plays everything at three quarters (measured on the CD music of Tomb Raider II: 1.33 times); by scene, 1.2 to 1.5 times.',
    'The console mixes neighbouring points where it shades (dithering); the CPU renderer of the engine, which draws the console\'s own video memory, never does. '
    'The picture of the graphics card has it, but the game does not read that one back.',
    'A light gun sees wherever it is aimed in the picture, on a dark place too, where a console\'s needs light.')


LARGEST = 1 << 32               # Windows starts no program of 4 GiB
JUSTIFIER = "is played with Konami's light gun, the Justifier, which this core does not have"
# The build translates the first disc's program. Of another disc's, the engine interprets the pages of 4 KB that are not the same (text_source_guard.h). Resident Evil 2's second disc: 91 % of
# the instructions interpreted, 51.5 frames a second where a console gives 60 (29 December 2026, one hidden run at low priority on the reference PC). To translate it too is for later.
OTHER_PROGRAM = 'has another program on its disc {disc} ({share} % of its pages differ from disc 1), which this core would interpret, likely below full speed'
PROGRAM_PAGE = 4096
# Of the four sets known whose programs are not the same, Abe's Exoddus differs by one page of 144 (0.7 %, one word), Resident Evil 2 by 70 %, Driver 2 by 99 %, Grand Theft Auto by all.
# Nothing lies between, so the limit is near the small one: a single page may hold the loop a game spends its time in. What is let through is counted on the disc's own route.
OTHER_PROGRAM_SHARE = 0.05


def pages_that_differ(first: bytes, other: bytes) -> float:
    """The share of the pages of `other`, a PS-X EXE, that are not in RAM what `first` puts there: what the engine would interpret of it. A page that `first` does not fill whole counts.
    Loaded at another address, it is another program whole."""
    from .psx_disc import PsExe
    if PsExe.parse(first).load != PsExe.parse(other).load:
        return 1.0

    def pages(data):
        head = PsExe.parse(data)
        base, text = head.load & 0x1FFFFFFF, data[0x800:0x800 + head.size]
        lead = base % PROGRAM_PAGE
        padded = bytes(lead) + text
        return {(base - lead) + at: (padded[at:at + PROGRAM_PAGE], max(at, lead), min(at + PROGRAM_PAGE, len(padded))) for at in range(0, len(padded), PROGRAM_PAGE)}
    there, wanted = pages(first), pages(other)
    return sum(there.get(at) != page for at, page in wanted.items()) / len(wanted)


def guns_of(serial: str | None) -> tuple[tuple[int, int], int]:
    """What the ports of a game hold here, 1 for a GunCon, and whether the player may put the pad instead (psx_guns.py's own numbers). The engine has no Justifier: a game of it is played
    with the pad, or not at all (`refusal`)."""
    from . import psx_guns
    guns = tuple(int(device == psx_guns.GUNCON) for device in psx_guns.devices(serial))
    return guns, psx_guns.choice(serial) if any(guns) else 0


def refusal(system: str, path, variant: str = '') -> str:
    """Why this core cannot run a game, in words after « it », '' when it can (`machine_cores.Core.refusal`). An unreadable file is no refusal: its conversion says
    what is wrong with it. A game of the Justifier that a pad plays too is taken, with the pad."""
    from . import psx_disc, psx_guns
    from .disc_zip import disc_path
    from .psx import playable
    try:
        opened = playable(disc_path(Path(path)))
        discs = list(psx_disc.describe(opened))
        shares = {n: pages_that_differ(boot_program(opened)[1], boot_program(opened, n - 1)[1]) for n, disc in enumerate(discs[1:], 2) if disc.exe_sha256 != discs[0].exe_sha256}
    except Exception:           # the readers raise what they meet, and the conversion that follows meets the same
        return ''
    if any(psx_guns.JUSTIFIER in psx_guns.devices(disc.serial) and not psx_guns.choice(disc.serial) for disc in discs):
        return JUSTIFIER
    return next((OTHER_PROGRAM.format(disc=n, share=round(100 * share)) for n, share in shares.items() if share > OTHER_PROGRAM_SHARE), '')


def bars() -> list[str]:
    """Why a game of this core is not published ([] when nothing stands in the way)."""
    return [reason for reason in (psxr_engine.publication_bar(),) if reason]


def convert(path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, icon_tags=True, boxart_dir=None, psx_bios=None, frames=3600, scan_level=None,
            standard_override=None, profile=None, emit=print, **unused) -> Path:
    """The batch's converter for this core: it opens the file as the machine's own converter does and gives back the finished game, its report written in `output`."""
    from . import psx as psx_input, psxr_report
    from .conversion_common import resolve_scan_level
    from .disc_zip import disc_path
    from .library import file_sha256
    from .packing import refuse_compression
    from .psx_conversion import _require_portable_toolchain
    from .report_schema import write_report
    _require_portable_toolchain()
    if profile is not None:
        raise ConversionError('PlayStation discs are read from their content; TOML cartridge profiles do not apply.')
    disc = psx_input.playable(disc_path(Path(path)))
    item = psx_input.read_input(disc)
    if standard_override not in (None, 'auto') and standard_override != (standard := psx_input.video_mode(item.path)):
        raise ConversionError(f'This disc is {standard.upper()}; its standard cannot be changed.')
    title = title or item.title
    if any(ord(letter) < 32 for letter in title) or len(title) > 160:
        raise ConversionError('Invalid PlayStation game title.')
    bios = psx_input.bios_for(item, psx_bios)
    if psx_bios and bios is None:
        raise ConversionError(f'No known {(item.region or "").upper()} PlayStation BIOS in {psx_bios}: the disc needs a BIOS of its own region (or no BIOS option, for the free OpenBIOS).')
    psxr_engine.bios_profile(bios)                      # a BIOS this engine does not know stops here, before anything is fetched or built
    emit('PlayStation (PSXRecomp): BIOS ' + (f'{bios.model} v{bios.version} (yours, embedded in the game).' if bios else 'OpenBIOS (free BIOS): no BIOS option was given.'))
    presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover, 'online_cover': online_cover, 'icon_tags': icon_tags,
                    'boxart_dir': boxart_dir, 'emit': emit}
    try:
        found = trial(disc, title=title, psx_bios=psx_bios, frames=frames, scan_level=scan_level, presentation=presentation, emit=emit)
    except NeedsOtherCore as error:
        emit(f'PlayStation (PSXRecomp): {error.detail}')
        raise
    if bars():
        raise NothingPublished(MEASURED.format(reasons=' '.join(bars()), report=found['report']))
    final, dressed = found.pop('game'), found.pop('dressed')
    if output is None:
        from .paths import games_directory
        output = games_directory(system_id='psx') / 'datas/reports' / item.sha256
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    refuse_compression(file_sha256(final), 'A PlayStation game carries its disc after the program: it is published as built, uncompressed (UPX would move the data the program reads).')
    report = psxr_report.common(found, item=item, bios=bios, level=resolve_scan_level(scan_level), dressed=dressed, final=final)
    write_report(output / 'conversion-report.json', report)
    shares = [row['interpreter_percent'] for row in report['final_checks']]
    emit(f'PlayStation (PSXRecomp): {title} ready (translated ahead of time; interpreter fallback {min(shares)}-{max(shares)} % of the routes\' instructions, counted; '
         f'{final.stat().st_size >> 20} MB with the disc inside).')
    return final
