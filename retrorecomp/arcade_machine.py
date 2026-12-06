"""What an arcade machine declares to the shared conversion loop (`arcade_conversion`) and to the shared player (native/arcade_player).

One `ArcadeMachine` per profile. The loop knows romsets, routes, references and reports; the machine knows its board. Nothing here names a chip.
See docs/ARCADE_PLAYER.md for the whole contract.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class CpuRow:
    """One processor of a set, in the order of the board's `cpus()`. `role` is report_schema's: main, sub, sub2, sub3, sound, sound2 or device."""
    role: str
    name: str
    native: bool = True        # False: an interpreted device (a V25, an i8751), counted and shown apart


@dataclass(frozen=True)
class Build:
    """What `ArcadeMachine.prepare` wrote. `cmake` defines a library named `board` (arcade_board() included); the loop adds the player, SDL and the resources."""
    analysis: dict             # numbers about the translation, for the report
    cmake: str                 # its own standards too (a C++20 library); languages C and CXX are already enabled
    regions: dict              # name: bytes, packed into the executable for ArcadeBoard.init (never a key file)
    state_sources: tuple       # files whose bytes decide what a quick state means (the machine's own; the loop adds the player's)
    notices: tuple = ()        # (name, text) of what only a pinned checkout carries


@dataclass(frozen=True)
class ArcadeMachine:
    system: str                                        # the profile's id
    label: str                                         # « System 16 »: messages and the report
    state_number: int                                  # this machine's number in a quick state's envelope (RR16_STATE_SYSTEM): its own, never reused
    read_set: Callable[[Path], object]                 # a CapcomSet or a subclass: verified against the catalogue
    game: Callable[[object], dict]                     # the catalogue's row of that set
    refusal: Callable[[dict], str]                     # why the set cannot be converted, or nothing
    cpus: Callable[[dict], tuple[CpuRow, ...]]
    # (project, set, game, observations) -> Build. Called once a pass, in the same folder, with what the runs so far observed.
    prepare: Callable[[Path, object, dict, dict], Build]
    # (known, new) -> True when the rows of `write_observed` add something; `known` is updated in place. It is the machine's own document.
    # A machine that translates everything at once never says True: the loop then makes one pass.
    merge: Callable[[dict, dict], bool]
    ports: tuple[str, ...]                             # the catalogue's port names, in the order of ArcadeInputs.port
    dips: Callable[[dict], list[dict]]                 # the catalogue's switches of the set
    audio_model: Callable[[dict], dict]                # the report's words on the sound, honest about what is a model
    video_model: Callable[[dict], dict]
    board_text: str                                    # « Retro-Recomp System 16B board adapted from MAME (BSD-3-Clause) »
    revisions: Callable[[], dict]                      # the pins the report names (mame_revision, cpu_cores_revision...)
    # (game, identity, level, frames) -> [(name, frames, script text)]: the machine's own scripted routes (a wheel, a yoke, guns, a cabinet without Start).
    # None: the pad routes of random_routes.py. The first one is « attract » when the level has it; one is named « play ».
    routes: Callable[..., list] | None = None
    probe_memory_mb: int = 256                         # the peak of one headless run, measured: core_budget divides the memory by it
    # game -> the rows of arcade_game.c the catalogue does not hold as such: {'analogs': [...], 'guns': n, 'start_is_button1': bool,
    # 'toggles': [(port name, mask[, name]), ...] of the controls that keep their place (MAME's PORT_TOGGLE); a named one says so in the window when it changes
    # (« Gear: High/Low » for a name of arcade_game.GEAR_NAMES, else « NAME: ON/OFF »),
    # 'when': [(port name, player from 0, action name, mask, switch port name, switch mask, value), ...] of the controls that exist only with that switch; one that the
    # catalogue does not have is added}
    controls: Callable[[dict], dict] = field(default=lambda game: {})
    # Shared paths, when the machine has some (path_profiles): (set, game, images, fresh observations) -> the report's `knowledge`. None: nothing is shared.
    knowledge: Callable[..., dict] | None = None
    # The set's identity -> the document `merge` takes, from the player's own recorded hints (F12): `arcade_hints.document` for the boards that keep the common rows.
    # It needs ArcadeBoard.each_observed. None: a play teaches nothing yet.
    hints: Callable[[str], dict] | None = None
    # game -> the script rows of the set's own gun adjustment from a blank memory, or None (D49: a gun game starts calibrated). The window plays them unseen on a
    # first start (no saved memory yet), so that a player alone with a mouse is not stopped by an adjustment that wants two players or a test menu. Inputs only.
    gun_setting: Callable[[dict], list[str] | None] | None = None
