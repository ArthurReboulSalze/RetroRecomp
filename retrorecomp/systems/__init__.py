"""Console profiles used by identification, batch conversion and output paths.

Each future console registers its own reader, converter and timing vocabulary.
No timing rule or cartridge format is shared implicitly between systems.

This module declares the types (`SystemProfile` and its data, each field with its default) and holds no behaviour: the
hooks a profile inherits are in `hooks.py`, the generic functions that read the registered profiles (identification,
option filtering, lookups) in `lookup.py`, and their names are re-exported here. A stamp hashes this module by the values
each machine resolves, not by its code (`stamp_inputs.VALUE_MODULES`): a field added with an empty default (None, False,
0, an empty text or collection) moves no machine's stamp, and tests/test_stamp_isolation.py keeps this module free of
logic. Nothing here names a console. The registration list
is `systems/registry.py`, which is not an input of any stamp: a new machine adds its profile module and one
line there. The lists (`ALL_PROFILES`, `PROFILES`, `EXPERIMENTAL_PROFILES`, `ROM_CANDIDATE_EXTENSIONS`) and
the profile constants (`MASTER_SYSTEM`...) are read from it on access (module `__getattr__`), so every
existing `from retrorecomp.systems import ...` keeps working.
"""
from __future__ import annotations

from dataclasses import dataclass

from .specs import (Catalogues, Identify, InputLayout, LibraryLayout, ObservedCode, PathSpec, ReportShape,  # noqa: F401
                    RomPatching, SharedKnowledge)
from .hooks import SHELL_NOTICE_FILES, STATUSES, ProfileHooks  # noqa: F401
from .lookup import (GENERIC_ARCHIVED_ROM_BYTES, ConsoleMismatchError, UnsupportedConsoleError,  # noqa: F401
                     archive_rom, archived_rom_limits, available_profiles, console_option_keys, convertible_profiles,
                     discover_roms, drop_foreign_options, find_profile, get_profile, profile_for_path, system_ids,
                     unsigned_option_keys)
# The lists and the profile constants are read from the registry when asked for (PEP 562).
from .lookup import module_getattr as __getattr__  # noqa: F401


@dataclass(frozen=True)
class Cpu:
    """One processor of a machine: its architecture, its role and the unit its
    interpreter-fallback counters use. Units are never added across CPUs."""
    arch: str
    role: str  # 'main' or 'sound'
    unit: str  # 'cycles' or 'instructions'


@dataclass(frozen=True)
class OptionKey:
    """A converter option only one family of consoles accepts.

    ``signature`` is False for options that tune how a conversion runs (worker
    counts) and must never change the export's request signature.

    ``kind`` says what the option is, so that the interface and the command line can build a control from it:
    'flag' (on or off), 'path' (a file the player supplies, saved relative to the export folder), 'choice' (one
    of ``choices``), 'count' (a number of workers, never shown) or 'plan' (a table the converter passes to
    itself, never shown). ``label`` is the interface string key of the control, or the text itself where no
    key exists; ``hint`` the key of its tooltip; ``default`` the value used when nothing was chosen.

    ``changes_run`` is True for an option that changes what the exported game computes frame by frame (a RAM
    size, a timer mode), as opposed to how the conversion searches, checks or presents it: such an option is
    part of the simulation identity (retrorecomp/simulation_identity.py). A 'path' option never is: a file is
    known by its contents, never by where the player keeps it."""
    name: str
    signature: bool = True
    kind: str = 'flag'
    label: str = ''
    hint: str = ''
    choices: tuple = ()
    default: object = None
    changes_run: bool = False


@dataclass(frozen=True)
class SimulationSource:
    """Per-game generated files that decide what a game computes, as the simulation identity hashes them
    (retrorecomp/simulation_identity.py): the translated code, the per-game tables and machine settings.

    ``pattern`` is a glob below the game's build project (``build_cleanup.report_project``), with forward slashes.
    ``drop`` names the lines left out of a file that also carries presentation (a line holding one of these words:
    the title, the converter version). ``keep``, a regular expression, is for a file of which only some values
    change the run: its matches alone are hashed, in the order found. Never listed: the embedded ROM or firmware
    (known by its SHA-256), icons, covers, resources, notices, build trees, and the files every game of one engine
    stamp shares."""
    pattern: str
    drop: tuple[str, ...] = ()
    keep: str = ''


@dataclass(frozen=True)
class Capabilities:
    """What a machine offers the player shell beyond a plain pad."""
    guns: tuple[str, ...] = ()
    mouse: bool = False
    keyboard: bool = False
    battery: bool = False
    disks: bool = False


class SystemProfile(ProfileHooks):
    """One console, described by data first (every attribute below has a
    default) and by a few hooks where the behaviour differs.

    Registries and branches elsewhere in the converter read these attributes
    instead of listing console ids (docs/STANDARDS.md, rule 3)."""
    id: str
    name: str
    extensions: tuple[str, ...]
    export_folder: str
    video_modes: tuple[str, ...]
    # 'experimental' or 'supported' (see the checklist in docs/STANDARDS.md).
    status: str = 'supported'
    scope_note: str = ''
    cpus: tuple[Cpu, ...] = ()
    # Cartridge circuits integrated and counted apart from the CPUs.
    cartridge_devices: tuple[str, ...] = ()
    # 'cartridge' (one image), 'romset' (several files in a ZIP), 'disk'.
    media_kinds: tuple[str, ...] = ('cartridge',)
    # Firmware the user supplies separately from the game.
    firmware: tuple[str, ...] = ()
    # Family of the quick-state ABI: consoles of one family share the format.
    quick_state_family: str = ''
    capabilities: Capabilities = Capabilities()
    # 'witnessed' (converted and played on Linux) or 'pending'.
    linux: str = 'witnessed'
    # Runtime-feedback record kinds (feedback.py) this console may write.
    feedback_kinds: frozenset = frozenset()
    # Most distinct records one game's record keeps (feedback.py): a power of
    # two from 4,096 to 65,536. Above 4,096 the file is version 2 (RUNTIME_FEEDBACK.md).
    feedback_limit: int = 4096
    # The machine's games keep a record of the places their interpreter ran while played, and its conversion reads it and says so
    # in its report (runtime_feedback). False for a machine whose games write none: its exports are then up to date without
    # one (freshness.current). A machine that says True and reports none gets no receipt: its games convert at every batch.
    records_play: bool = True
    # (extension, most bytes) of the cartridges this machine reads from a ZIP (systems.archived_rom_limits).
    archived_rom_limits: tuple[tuple[str, int], ...] = ()
    default_frames: int = 3600
    # The discovery budget function of scan_levels this machine's converter reads (`<name>_budget`); None when it reads only
    # the shared long routes. Its value for the level converted is part of the request (freshness, scan_levels.budget).
    scan_budget: str | None = None
    quick_frames: int = 1800
    # How the result summary counts the fallback: 'cycles' or 'opcodes'.
    fallback_display: str = 'cycles'
    # The title comes from the romset description, not the file name.
    title_from_romset: bool = False
    # The converter publishes the executable itself unless the batch, which
    # publishes it, says otherwise (``publish_result=False``).
    converter_publishes: bool = False
    # Console-specific converter options. The batch lets each one through to
    # this console's converter only; every other console never sees it.
    option_keys: tuple[OptionKey, ...] = ()
    # The option (one of option_keys) that carries the batch's worker count.
    parallel_games_option: str | None = None
    # The per-game generated files of the simulation identity (retrorecomp/simulation_identity.py). A machine that
    # translates code and lists none gets no identity (None, with the reason), never a weaker one.
    simulation_sources: tuple[SimulationSource, ...] = ()
    # The game's key in the paths banks is only known once a conversion has run (Neo Geo: a ZIP set
    # has no prepared cartridge before). The batch then computes the request parts again before it
    # writes the receipt, so that the receipt carries what the conversion used.
    knowledge_identity_after_conversion: bool = False
    # The data below is what the registries elsewhere used to hold for every console (docs/NEW_MACHINE.md).
    # ``None`` means the machine has no entry in that registry (it declines it, on the record).
    path_spec: PathSpec | None = None
    report_shape: ReportShape | None = None
    catalogues: Catalogues | None = None
    library_layout: LibraryLayout | None = None
    input_layout: InputLayout | None = None
    shared_knowledge: SharedKnowledge | None = None
    # The 68000 computers that run their programs from RAM declare where their instruction bodies come from (m68k_observed.py).
    observed_code: ObservedCode | None = None
    # The host-kit adapter file below native/hostkit (hostkit.py), for the machines on the common host kit.
    host_adapter: str | None = None
    # Recognition of a file (systems.profile_for_path) and the machine's presence in an installation.
    identify: Identify = Identify()
    # How a player's patch applies to this machine's games, when the rule of the file's kind does not fit (rom_patch.py):
    # None follows that rule (a whole file, one track of a .cue; not yet for romsets, archives, CHD, folders).
    rom_patching: RomPatching | None = None
    # The machine is only convertible when the installation carries its files (``available``).
    developer_only: bool = False
    # The shared groups of source files (stamp_inputs.py, keys ``shares:<name>``) this machine's game is built from:
    # a machine that reuses the Mega Drive code generator names it here instead of editing a list of consoles.
    stamp_groups: tuple[str, ...] = ()
    # The notices of the third-party components compiled into this machine's games, as paths below the bundle root
    # (retrorecomp/notices.py builds the embedded text from them). Each file is a stamp input of the machines that declare
    # it and of no other (stamp_inputs.py reads these lists), so a machine's notice moves no other machine's stamp.
    notice_files: tuple[str, ...] = ()
    # Notices only some of the machine's games embed (the Atari ST: EmuTOS, when the game boots it).
    optional_notice_files: tuple[str, ...] = ()
    # False for a program that is not built on the common player shell: it then names every notice itself.
    shell_notices: bool = True
    # True for a program whose build does not compile the common player shell (native/hostkit/shell): ScummVM is its own player.
    # The runtime the shell links (stamp_inputs, `family:shell`) is owned by every other machine.
    standalone_player: bool = False
    # Multiplayer (retrorecomp/netplay, the multiplayer branch). `netplay_session`: the export answers a session (its host-kit
    # adapter gives a digest, so two copies can be compared): the converter offers it in the Multiplayer window and the
    # Compiled Games right-click. `netplay_portable`: its mixed-build gate passed (two exports of one dump differing only by
    # their learned paths compute the same frames), so the lobby compares them without the learned paths and nobody
    # recompiles; raise it only with a passed gate (.build/multiplayer/MIXED_BUILD_GATE.md). `netplay_seats`: the players a
    # room seats in one controller per player (`netplay_seats_ceiling`: the most a board has; its report and HELLO say the
    # game's own). `netplay_shared_only`: one set of controls (the handhelds): input sharing only.
    netplay_session: bool = False
    netplay_portable: bool = False
    # `identity_trailer`: the batch appends the report fields the lobby compares to the published executable
    # (retrorecomp/export_identity.py). False for a program that reads data of its own from the end of its file (ScummVM's pack).
    identity_trailer: bool = True
    # `bundle_home`: its games keep their files where RETRO_RECOMP_HOME says (a bundle's folder) and show the host kit's
    # « Switch game » tile (retrorecomp/bundle_format.py, docs/BUNDLES.md). The batch records it in the report
    # (`bundle_home`); only such games go into a bundle. True for a machine whose every data path was checked.
    bundle_home: bool = False
    netplay_seats: int = 2
    netplay_seats_ceiling: bool = False
    netplay_shared_only: bool = False
    # `netplay_link_seats`: the link cable plays in a session with that many consoles (one per seat, every PC running all of
    # them: the link contract of 20 Nov 2026); 0 until the machine's link is proven two seats on one PC.
    netplay_link_seats: int = 0
    # `netplay_gun_pad`: a one-gun game still reads port 2's pad beside the gun (its adapter's pointer_keeps_player2, said again by
    # the HELLO's CAP_GUN_PAD), so the lobby may offer « a gun and a pad » (gun_modes.choices). False where the gun takes port 2.
    netplay_gun_pad: bool = False
    # `netplay_rollback`: the multiplayer mode its exports play in, smooth (rollback: the export saves and loads its state in
    # memory, HELLO's snapshot capability) or the delay tier (False). The README's machine table reads it, and so does the host's
    # automatic choice (`rollback.choose_tier`): a machine that says False may still give snapshots, for the host's F8 / F9 in a match.
    netplay_rollback: bool = True
