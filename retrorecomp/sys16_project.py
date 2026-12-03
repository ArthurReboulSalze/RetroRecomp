"""What the boards of the System 16A, 16B and System 18 share at the conversion: the images of a set, its project, what the shared arcade player takes.

The 68000 comes from `m68000_boards`, the sound Z80 from `z80_boards`, what an encrypted processor executes from `sega_decrypt` and the player's own key
file. A machine describes its boards (`Board`) in its own module, `sys16_board` or `sys18_board`, so that one's chips are in no stamp of the other. ROM data only
goes to the private build folder.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import arcade_hints, arcade_regions, board_places, m68000_boards, sega_decrypt, sys16, sys16_catalogue, z80_boards
from .arcade_machine import ArcadeMachine, Build, CpuRow
from .conversion_common import write_if_changed
from .neogeo_build import GEOLITH_REV, pinned_dependency
from .paths import ASSETS
from .ym_opm import REPOSITORY as YMFM_REPOSITORY, REVISION as YMFM_REVISION

REGION_ROM, REGION_WORK, REGION_IMAGE = 1, 2, 3                          # sys16_core.inc
# What every board compiles. The library `sys16` is made of the .c files of these and of the board's own.
COMMON_FILES = ('sys16_machine.h', 'sys18_guns.h', 'sys16_bat.h', 'sys16_core.inc', 'mcs51/mcs51.c', 'mcs51/mcs51.h', 'sega_arcade/sega_315_5195.c', 'sega_arcade/sega_315_5195.h',
                'sega_arcade/sega16_video.c', 'sega_arcade/sega16_video.h', 'sega_arcade/sega_encrypted_68000.h')
IMAGES = ('maincpu', 'soundcpu', 'tiles', 'sprites')


@dataclass(frozen=True)
class Board:
    """One board. `model`: its SYS16_MODEL. `rom_boards`: the catalogue's names and the board's numbers (empty: no choice). `starts`: the init functions of the
    catalogue's sets whose behaviour the board has, beside init_generic_*. `fm`: the stage function, the CMake text, what the library links and the source of the state."""
    model: str
    unsupported: Callable[[dict], str]                                   # the machine's own catalogue's reason
    files: tuple[str, ...]
    z80: Callable[[int, bool], z80_boards.BoardZ80]                      # (bytes of the sound ROM, encrypted)
    fm_stage: Callable[[Path, Path], None]
    fm_source: str
    fm_sources: str = ''                                                 # compiled into the library itself
    fm_cmake: Callable[[], str] = str
    fm_links: str = ''
    rom_boards: dict = field(default_factory=dict)
    second_rom: dict = field(default_factory=dict)                       # ROM boards whose games read their second ROMs away from the first: (offset, 68000 address), for an FD1089
    starts: frozenset = frozenset()
    mappers: frozenset = frozenset()
    four_players: frozenset = frozenset()                                # the init functions of sets with more than two players' ports
    guns: frozenset = frozenset()                                        # and of those with light guns
    balls: frozenset = frozenset()                                       # and of those with trackballs the board reads
    images: Callable[[dict], dict] = lambda built: {name: built[name] for name in IMAGES}


def refusal(board: Board, game: dict) -> str:
    """Why the set cannot be converted, or nothing. The catalogue's own reasons come first."""
    if (reason := board.unsupported(game)):
        return reason
    if board.rom_boards and game['board'] not in board.rom_boards:
        return 'This set uses a ROM board the converter does not model.'
    if game['mapper'] not in board.mappers:
        return 'This set has a protection the converter does not support yet.'
    if not game['init'].startswith('init_generic_') and game['init'] not in board.starts:
        return 'This set has controls or a start state of its own that the converter does not support yet.'
    return ''


def native_files(board: Board) -> tuple[str, ...]:
    return COMMON_FILES + board.files


def board_bytes(board: Board, game: dict) -> bytes:
    """What sys16_board.c reads of the set: its ROM board, the older tile format, the ports of players three and four (bit 0), the guns (bit 1) or the trackballs (bit 2)."""
    return bytes((board.rom_boards.get(game['board'], 0), int(game['alternate_tiles']), int(game['init'] in board.four_players) + 2 * int(game['init'] in board.guns) + 4 * int(game['init'] in board.balls)))


def regions(board: Board, game: dict, found) -> dict[str, bytes]:
    """The images of a set (sys16.read_set), read again from the player's archive and checked again. An encrypted processor adds what it executes:
    `opcodes` (one image a state for an FD1094, described by `states`) and `soundopcodes`. The key stays in the player's archive."""
    built = arcade_regions.assemble(game, arcade_regions.members(found, 'System 16'), 'System 16')
    images = board.images(built)
    label = f"System 16 set {game['set']}"
    if game['mapper'].startswith('fd1094'):
        states = sega_decrypt.fd1094(images['maincpu'], built['maincpu:key'], label)
        images.update(opcodes=b''.join(states.images), states=states.table)
    elif game['mapper'] in ('fd1089a', 'fd1089b'):
        rom, split = images['maincpu'], board.second_rom.get(game['board'], (0, 0))[0]
        parts = ((rom[:split], 0), (rom[split:], board.second_rom[game['board']][1])) if split else ((rom, 0),)
        images['opcodes'], images['maincpu'] = (b''.join(part) for part in zip(*(sega_decrypt.two_images(game['mapper'], part, built['maincpu:key'], label, address)
                                                                                 for part, address in parts)))
    elif game['mapper'] == 'mc8123':
        sound = images['soundcpu']
        images['soundopcodes'], data = sega_decrypt.two_images('mc8123', sound[:0x8000], built['soundcpu:key'], label)
        images['soundcpu'] = data + sound[0x8000:]
    if 'i8751' in game['mapper']:
        images['i8751_program'] = built['mcu'][:0x1000]          # the game cannot run without it: it goes with the player's other ROMs, as the V25's on the System 32
    return images


def sources() -> tuple[Path, Path]:
    """The pinned checkouts: Geolith (the two processor cores) and ymfm."""
    return (pinned_dependency('geolith-libretro', 'https://github.com/libretro/geolith-libretro.git', GEOLITH_REV),
            pinned_dependency('ymfm', YMFM_REPOSITORY, YMFM_REVISION))


def cpus(board: Board, images: dict[str, bytes]) -> tuple[tuple, tuple]:
    """(68000, Z80) as the two shared modules want them. The 68000's ROM is swept whole, once for each image an encrypted one executes; its work RAM and the
    Z80's sample banks follow what a run saw."""
    size = len(images['maincpu'])
    regions_68k = (m68000_boards.CodeRegion('rom', REGION_ROM, size, swept=True),
                   m68000_boards.CodeRegion('work', REGION_WORK, 0x4000, base=0xffc000, dense=False),
                   *(m68000_boards.CodeRegion(f'rom{n}', REGION_IMAGE + n - 1, size, swept=True) for n in range(1, len(images.get('opcodes', b'')) // size)))
    return ((m68000_boards.BoardCpu(0, regions_68k, encrypted='opcodes' in images),), (board.z80(len(images['soundcpu']), 'soundopcodes' in images),))


def executed(images: dict[str, bytes]) -> dict[str, bytes]:
    """What the 68000 executes, by the name of its code region."""
    size, opcodes = len(images['maincpu']), images.get('opcodes') or images['maincpu']
    return {f'rom{n}' if n else 'rom': opcodes[n * size:(n + 1) * size] for n in range(len(opcodes) // size)}


def write_project(project: Path, board: Board, images: dict[str, bytes], observed: dict | None = None) -> dict:
    """The sources of one set's board, with the native steps of both processors. `observed`: {'m68k': ..., 'z80': ...} as the program reports them."""
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    observed = observed or {}
    main, sound = cpus(board, images)
    geolith, ymfm = sources()
    for name in native_files(board):
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(target, (ASSETS / 'native' / name).read_bytes())
    board.fm_stage(project, ymfm)
    m68000_boards.stage(project, main)
    rows = m68000_boards.observed_rows(main[0], observed['m68k']) if observed.get('m68k') else {}
    analysis = {'m68k': m68000_boards.generate(project, main, {0: executed(images)}, {0: rows})[0]}
    z80_boards.stage(project, sound, geolith)
    analysis['z80'] = z80_boards.generate(project, sound[0], geolith, images['soundcpu'], observed.get('z80'),
                                          images['soundopcodes'] + images['soundcpu'][0x8000:] if 'soundopcodes' in images else None)
    return analysis


def cmake(board: Board, images: dict[str, bytes]) -> str:
    """The library `sys16`, for the reference program and the game."""
    main, sound = cpus(board, images)
    files = [name for name in native_files(board) if name.endswith('.c')]
    folders = sorted({name.rpartition('/')[0] for name in files if '/' in name})
    return (m68000_boards.cmake(main) + z80_boards.cmake(sound) + board.fm_cmake() + f'''add_library(sys16 STATIC {' '.join(files)} {board.fm_sources})
target_compile_definitions(sys16 PUBLIC SYS16_MODEL={board.model})
target_include_directories(sys16 PUBLIC ${{CMAKE_CURRENT_SOURCE_DIR}} PRIVATE {' '.join(folders)} ymfm)
target_link_libraries(sys16 PUBLIC m68000_cpu0 m68000_sched z80_cpu0 {board.fm_links})
''')


# ---------------------------------------------------------------- the shared arcade player

def prepare(board: Board, project: Path, found, game: dict, observations: dict) -> Build:
    """The board's sources for `arcade_conversion`: the library `board`, and what the game carries."""
    images = regions(board, game, found)
    analysis = write_project(project, board, images, observations)
    write_if_changed(project / 'sys16_board.c', (ASSETS / 'native/sys16_board.c').read_bytes())
    geolith, _ = sources()
    return Build(analysis, cmake(board, images) + 'add_library(board STATIC sys16_board.c)\ntarget_include_directories(board PRIVATE .)\ntarget_link_libraries(board PUBLIC sys16)\n',
                 {**{name: data for name, data in images.items() if name != 'states'}, 'board': board_bytes(board, game) + images.get('states', b'')},
                 tuple(project / name for name in (*native_files(board), board.fm_source, 'sys16_board.c', 'm68000_board_cpu.c', 'm68000_board_sched.c', 'z80_board_cpu.c')),
                 (('m68k/readme.txt', (geolith / 'src/m68k/readme.txt').read_text(encoding='utf-8')),
                  ('z80.c', (geolith / 'src/z80/z80.c').read_text(encoding='utf-8').split('*/', 1)[0] + '*/')))


def revisions() -> dict:
    return {'mame_revision': sys16_catalogue.MAME_REVISION, 'cpu_cores_revision': GEOLITH_REV, 'ymfm_revision': YMFM_REVISION,
            'native_cpu': 'guarded 68000 (static sweep of the program ROM, of every decrypted image of an encrypted one) and guarded Z80 at every byte of its program ROM'}


def cpu_rows(game: dict) -> tuple[CpuRow, ...]:
    devices = [name for name, present in (('i8751', 'i8751' in game['mapper']), ('uPD7751', game.get('speech'))) if present]
    return (CpuRow('main', '68000'), CpuRow('sound', 'Z80'), *(CpuRow('device', name, native=False) for name in devices))


def machine(system: str, label: str, state_number: int, catalogue, board_of: Callable[[dict], Board], ports: tuple[str, ...], audio_model, hertz: Callable[[dict], float],
            controls: Callable[[dict], dict] = lambda game: {}, routes: Callable[..., list] | None = None) -> ArcadeMachine:
    """The `ArcadeMachine` of one of the two machines."""
    return ArcadeMachine(
        system=system, label=label, state_number=state_number, read_set=lambda path: sys16.read_set(path, system),
        game=lambda found: catalogue.by_set()[found.set_name], refusal=lambda game: refusal(board_of(game), game), cpus=cpu_rows,
        prepare=lambda project, found, game, observations: prepare(board_of(game), project, found, game, observations), merge=lambda known, new: board_places.merge(known, new, ('m68k',)),
        hints=lambda identity: arcade_hints.document(system, identity, ('m68k', 'z80')), ports=ports,
        dips=catalogue.dips, audio_model=audio_model,
        video_model=lambda game: {'standard': 'arcade', 'visible_pixels': [320, 224], 'hz': hertz(game), 'rotation': game.get('rotation', 0), 'display_aspect': '4:3'},
        board_text=f'Retro-Recomp {label} board adapted from MAME (BSD-3-Clause)', revisions=revisions, controls=controls, routes=routes)
