"""The inputs of the stamps, as data (docs/STANDARDS.md rules 4 and 5).

This module holds tables and no logic (but for the derivation of one CPU family's
owners from the profiles). `compilation_inputs` reads it to compute
the stamps (game, host and build) of each console's exported games.

* `INPUTS` is the explicit, reviewed manifest: every converter module and every
  file that may enter a stamp, grouped by the consoles that own it: the groups
  several consoles own here (`SHARED_INPUTS`), the files of one console in its
  own `machine_inputs/inputs_<machine>.py`. Nothing is
  discovered on disk. They are the only places an owner is stated (there is no
  default scope by file name); the consoles of a CPU family come from the
  profiles. A file or module that is not listed here is ignored by the stamps,
  and a listed one that is missing is an error. A new file is therefore added
  here, with its owners, when it is created;
  `tests/test_stamp_inputs.py` fails when a tracked file is neither listed nor
  declared out of the stamps, and when a listed file is not bundled in the
  executable.
* `INTERFACE_MODULES` are modules no stamp ever hashes. This module and
  `compilation_inputs` are among them: they define how a stamp is computed and
  what it covers, and that is already visible in the stamps, which hash the
  names and contents of the inputs actually listed. Hashing them as game code
  moved every console's stamp whenever a console's file list, the interface
  list or `LEGACY_GAME_STAMPS` was edited. A change of the algorithm itself
  must bump the label in `compilation_inputs` (`STAMP_LABEL`); a test pins the
  output of the algorithm on a fixed synthetic input. `systems/registry.py`, the
  registration list of the machines, is one too: registering a machine moves no
  other console's stamp.
* The role tables (`HOST_*`, `BUILD_MODULES`) say which stamp a listed input
  feeds; `JUDGE_MODULES` are modules no stamp hashes because they judge and never
  build, and `VALUE_MODULES` are hashed by the values each machine resolves, not by
  their code. See docs/UPGRADES.md, "Roles".
* `LEGACY_GAME_STAMPS` lists the game stamps of the previous release only, whose
  exports stay upgradable. Editing it never changes a stamp.
"""

from . import interface_strings, machine_inputs
from .systems import ALL_PROFILES

# Owner of an input that every console uses (including a console added later).
ALL = '*'

# The consoles that own the files of one CPU family: those whose profile declares the CPU. A machine with that CPU
# joins the family by being registered (systems/registry.py), not by an edit here.
M68000_FAMILY = tuple(profile.id for profile in ALL_PROFILES if any(cpu.arch == 'm68000' for cpu in profile.cpus))
# The machines on the 16-bit host family (quick-state ABI 'rr16') and those on the host kit (they name an adapter).
RR16_FAMILY = tuple(profile.id for profile in ALL_PROFILES if profile.quick_state_family == 'rr16')
HOST_KIT_FAMILY = tuple(profile.id for profile in ALL_PROFILES if profile.host_adapter)


def unit_owner(machine: str, unit: str) -> str:
    """The owner name of one stamp unit of a machine (declared in retrorecomp/stamp_units.py), as an owner tuple holds it:
    'konami/tmnt2'."""
    return f'{machine}/{unit}'


def sharing(group: str) -> tuple:
    """The machines whose profile reuses one shared group of files (`SystemProfile.stamp_groups`)."""
    return tuple(profile.id for profile in ALL_PROFILES if group in profile.stamp_groups)


INTERFACE_MODULES = frozenset(('__init__', 'i18n', 'interface_strings',
                               # Retro-Anvil's git: serves the pinned upstream trees from archives, checked against their
                               # recorded digests (assets/anvil-sources.json); the files are the ones git checks out.
                               'anvil_git',
                               # A game made once more for the Android app from its own conversion: it writes no game of the PC, and a
                               # phone's game has a mark of its own (android_build.made).
                               'android_kit', 'android_app', 'android_build', 'android_copies', 'phone_link', 'phone_work',
                               # How many compiler jobs and side-by-side processes a conversion may use right now: it
                               # changes how long a conversion takes, never what it builds or checks.
                               'core_budget',
                               # The compiled-code cache (ccache objects, recorded compiler profiles) and its Options line: it
                               # gives back what the compiler made from the same inputs, so it changes how long a build takes,
                               # never what it builds (a build with it is byte for byte one without it, docs/BUILDING.md).
                               'object_store',
                               # The services of the window (the Rust program in gui/, which asks them over `RetroRecomp.py _bridge`),
                               # split by responsibility, and what opens the window (window.py).
                               'gui_common', 'queue_import', 'conversion_run', 'shared_run', 'ui_bridge', 'window',
                               'ui_bridge_options', 'options_service', 'ui_bridge_games', 'reconvert_run', 'rom_from_export', 'disc_unpack',
                               # The same for arcade romsets (the loaders undone), Neo Geo cartridges and Spectrum snapshots; and what a game does not
                               # give back of its original, put after its published program, which never reads it (1.20.0).
                               'romset_from_export', 'neogeo_unprepare', 'zxs_from_export', 'kept_original',
                               # The games whose reconversion from their export failed (asked for their original), and the firmware taken back
                               # from a game for its reconversion (1.20.0).
                               'take_back_marks', 'firmware_back', 'cover_requests', 'ui_bridge_online',
                               'ui_bridge_front_end', 'board_data', 'ui_bridge_multiplayer', 'ui_bridge_nearby', 'ui_bridge_phone', 'ui_bridge_extras',
                               # the box-art cache's size, its measure and « Clear » (Options › Disk space): the window's pictures
                               'box_art_cache',
                               'console_menu',
                               # the system's own dialog to choose a folder or files (ctypes, zenity), for the window's pickers
                               'native_dialog',
                               # Find firmware in a folder (Options): reads the player's files, writes only the Options fields.
                               'firmware_search',
                               # What each firmware field holds, said in a line of the Options page.
                               'firmware_held',
                               # Copies the firmware the search found into datas/bios (the player's order): no game reads it.
                               'firmware_store',
                               # The BIOS folder as a tree like the machine picker's, its lookup and the copy of the firmware found.
                               'bios_tree',
                               # The ROM folder mapping (a front-end's folder names under one root) and its bridge requests.
                               'rom_folder_map', 'ui_bridge_roms',
                               # The row's « Replace » / « Keep both » and the « Remove » after it, for the exes made one per disc.
                               'ui_bridge_earlier', 'ui_bridge_copies', 'ui_bridge_setup', 'first_start',
                               # Which BIOS a conversion is given, the player's own or a free one we ship: the archive's identity is in the request.
                               'ui_bridge_bios', 'bios_choice',
                               # Front-end: the compiled games as a wall of box art (another view of Compiled Games).
                               'front_end', 'front_end_common',
                               # the multiplayer window's logic without an interface, shared by the bridge's services
                               'multiplayer_services',
                               # What a game the converter starts says (datas/logs/games, cut to 64 KB, 20 kept): no game reads it.
                               'game_logs',
                               # The command line for people and agents (docs/COMMAND_LINE.md): the commands, their exit codes and
                               # JSON, the diagnostic bundle, and the sync the window's Knowledge menu shares with it.
                               'cli_support', 'cli_commands', 'cli_doctor', 'base_sync',
                               # Custom settings per game (HOST_KIT.md D36): the profile file and the launch variable, converter side.
                               'game_profiles',
                               # This PC's wheels and camera gun, copied between the consoles' settings files before a game starts.
                               'device_settings',
                               # Conversion time estimates in the window (assets/conversion-times.json); a conversion never reads them.
                               'time_estimates',
                               # The log panel's welcome and the developer's message to the players, read from the site at start.
                               'announcement',
                               'updater', 'linux_desktop', 'queue_state',
                               # « At most every N seconds, always the first and the last »: the progress throttle the window's
                               # services, the command line and the updater share; it decides when a line is shown only.
                               'throttle',
                               # SDL's switches that keep the PC's real pads out of a game started with no window: how a run is watched, never
                               # what a game is.
                               'hidden_runs',
                               # Every sending and download told to the window's bar: it says what happens, and changes nothing of it.
                               'transfers', 'game_presence',
                               # The conversion line that takes new games while it runs (the window's runs and
                               # reconversions); it calls convert_in_groups and changes nothing a game is or does.
                               'live_queue',
                               # « Convert at low priority »: the window lowers its process while the line runs.
                               'run_priority',
                               # The window's Pause (U13): suspends the conversions' processes and resumes them; changes nothing
                               # a process computes, only when it runs.
                               'conversion_pause',
                               # A cover applied to an export's executable and its start check (never a reconversion); the readable
                               # title of a dump (its fingerprint in a DAT, its media, a typed one).
                               'cover_apply', 'cover_start', 'game_titles',
                               # The names the game list shows (« Rename », the automatic « (2P) » / « (4P) »): kept in the data
                               # folder, never in an export, a report or a request (1.15.2).
                               'game_names',
                               'credits_music', 'compiled_games',
                               # « Delete game… » of Compiled Games (the exe, its report, the saves when asked).
                               'game_removal',
                               # Bundles (« Coffret », docs/BUNDLES.md): the file format and its assembly from games already published and
                               # proved; a bundle stores each game's executable byte for byte and moves no stamp of any game.
                               'bundle', 'bundle_format',
                               # The bundles already made, in the window: found, renamed, deleted, and the bridge requests of their menus.
                               'bundle_files', 'ui_bridge_bundles',
                               # « Other » in the front-end: the player's own programs, their shortcuts, covers and start. Never a game.
                               'other_programs', 'other_shortcuts', 'other_start', 'ui_bridge_programs',
                               # A PlayStation game whose discs were once converted one per exe: its new card made from theirs
                               # at its first delivery (never over a card; the old ones only read). A save, never a game.
                               'psx_cards', 'psxr_cards', 'psxr_gate',
                               # The scores of a Neo Geo game made with the player's own BIOS, for the same game made with the free one:
                               # a save at its first delivery, never over one; the old one only read. Never into a game.
                               'neogeo_takeover',
                               # The exes made of a game's parts before they were one game (one exe per disc before 1.20.0): found,
                               # « Replace » takes disc 1's name, « Remove » sends them to the Recycle Bin. Never into a game.
                               'earlier_exports',
                               # The player's own copies of a converted game: found, kept, or removed on the window's answer once the
                               # game is converted. Never into a game.
                               'player_copies',
                               # The newest version an export is compatible with (the library only; reads the stamps).
                               'compatibility',
                               'report_schema',
                               # Do two exports compute the same frames (multiplayer): hashes generated sources after a
                               # conversion, for its report; it changes nothing a game is or does, and its own schema
                               # number is part of what it hashes.
                               'simulation_identity',
                               # The multiplayer recipe: makes and checks a ROM-free document and starts a conversion in
                               # recipe mode (the mode itself is in knowledge, feedback and core, which are hashed, and in
                               # batch, a judge module in no stamp: see JUDGE_MODULES and freshness.JUDGE_REVISION).
                               'netplay_recipe',
                               # The netplay worker on the delay tier (the package retrorecomp/netplay): it starts
                               # finished games in a session and drives them through their pipes; no conversion
                               # reads it and it changes nothing a game is or does.
                               'netplay', 'session_pipe', 'session_game', 'input_records', 'session_transport',
                               'link_simulator', 'lockstep', 'link_measure', 'time_sync', 'worker_channel', 'worker', 'worker_client',
                               'scripted_inputs', 'launch',
                               # How a light-gun game is played in a match (the lobby's modes and the reviewed table by dump).
                               'gun_modes',
                               # Which special controls a converted game reads (guns, wheels, pedals...): the lists' column and the
                               # front-end's « Light Gun » category read it from the report and the catalogues; it builds nothing.
                               'special_controls',
                               # The rollback tier of the driver (a subclass of `lockstep`): it only commands a game through the same pipe.
                               'rollback',
                               # A match that runs takes a player (session ABI 11): a mixin of `lockstep`, the same pipe and records.
                               'late_join',
                               # Stage 2, the local-network room (lan_transport is the only module of the package that imports
                               # socket): the invitation, the keys and handshake, the control and datagram codecs, the limits,
                               # the host's log, the room's worker and the command line of the two-PC test.
                               'invitation', 'internet_key', 'reach', 'adapters', 'firewall_check', 'handshake', 'sealing', 'control', 'datagram', 'limits', 'room_log', 'lan_transport', 'lan_late', 'lan_also',
                               'room_worker', 'room_cli', 'lag_link',
                               # Finding the PCs nearby and calling one (M1): the pure packets and answers, and their sockets.
                               'nearby', 'nearby_transport',
                               # The online games list (M2): the contract's bounds, files, answers and sealing, and the
                               # converter's side of the site's five calls (paced by the site, never faster).
                               'online_list', 'online_rooms',
                               # The room's side of the list: the Public room's ping probe and the max ping at entry.
                               'ping_probe', 'lan_online', 'dual_stack', 'ipv6_address', 'reach6', 'room_ipv6',
                               # The lobby: its rules (a pure state machine for the host and one for each guest), the check of
                               # the host's game against the player's own compiled games, and the converter's side of it (the model
                               # the window draws and the controller that answers from the library). They read the inventory
                               # and the conversion reports; no conversion reads them and no game is changed by them.
                               'lobby', 'lobby_check', 'lobby_client',
                               # The seat mapper (one controller per player, or input sharing: everyone OR-merged or turns with a
                               # token): a pure function of the confirmed frame's records that the lockstep driver applies before
                               # it tells its game what to run. It changes no game: a game only ever receives port words.
                               'seat_map',
                               # Declares the pinned upstreams per machine (docs/UPSTREAMS.md); a conversion never reads it.
                               'upstreams',
                               # Measures the time of each phase of a conversion; changes nothing a game is or does.
                               'timings',
                               'game_details','game_metadata','rom_sources',
                               # EmulationStation's gamelist.xml beside the games, written after a conversion and read for the card.
                               'gamelist_xml',
                               # The icons of the games folder and of each machine's folder in the file manager (desktop.ini, .directory):
                               # placed after a conversion and when the option changes; no host, build or game module imports it.
                               'folder_icons',
                               # Sharing discoveries never runs during a conversion.
                               'knowledge_build','knowledge_exchange','kept_base','base_download','online','shared_batch',
                               # knowledge_exchange.py's parts (rule 12): the .rrknowledge document and the base's archive.
                               'knowledge_document', 'knowledge_base_archive',
                               # online.py's parts (rule 12): the service plumbing, the account, the leaderboard, the
                               # uploads, the paths received and the problem reports.
                               'online_link', 'online_account', 'online_board', 'online_sharing', 'online_base', 'online_reports', 'conversion_counts',
                               # How the converter's own requests to the service are opened and tried again.
                               'service_link', 'report_queue', 'reports_sent',
                               # Finds the system CA bundle for the frozen Linux converter's own HTTPS requests; no game reads it.
                               'tls_roots',
                               # Removes build folders once a game is published;
                               # it never changes what a game is or does.
                               'build_cleanup',
                               # Places the player's own MSU-1 pack beside a published Super Nintendo game (a link or a copy):
                               # files the game looks for when it starts, never read by a conversion or put into a game.
                               'msu1_pack',
                               # Applies the player's own patch (a ROM hack, a translation) to a copy of their dump before it is
                               # queued: the copy is a game of its own, known by its SHA-256 like any dump; how a given dump
                               # converts never depends on these modules (4 December 2026).
                               'rom_patch', 'rom_patch_formats',
                               # The registration list of the machines: a new machine adds one line there and
                               # no other console's stamp moves (docs/NEW_MACHINE.md).
                               'registry',
                               # The files each machine owns alone (one module per machine, added below the list): the manifest's own data.
                               'machine_inputs',
                               # The definition of the stamps: see the docstring above.
                               'compilation_inputs', 'stamp_inputs', 'stamp_exclusions',
                               # The SHA-256 pins of the arcade catalogues (sliced files, see SLICED_FILES): checked when a
                               # catalogue is read; a set's game stamp hashes its own record, never the whole file's pin.
                               'catalogue_pins',
                               # The per-game tables (stamps after 1.15.0; 7 December 2026): data only, read by game inputs; a
                               # game's request holds what they say of it (request_rows.py).
                               'gun_rows', 'md_rows', 'megadrive_cartridges', 'snes_rows', 'amiga_rows', 'nes_rows',
                               # Cover name aliases: data only; covers never make a game stale.
                               'cover_aliases',
                               # The stamp units of the machines that have them and each set's unit (stamps after 1.15.0, P1):
                               # which stamps exist, never what a game is; a game's request holds its unit's stamps.
                               'stamp_units',
                               # The cores of the machines that have several (1.15.2): which core a request names and which stamp
                               # unit that is; a game's request holds its core's stamps, a primary-core request today's.
                               'machine_cores')) | frozenset(machine_inputs.MODULES) | frozenset(interface_strings.MODULES)

# Modules that judge, never build (docs/UPGRADES.md, "Roles"): they decide whether an export is current, schedule and
# organise conversions, say where files live, choose how long discovery runs, or record what happened, and put nothing into
# a game's generated code, build, embedded resources or runtime. No stamp hashes them, like the interface modules: a change
# to one moves no stamp. A module whose change could alter what a built game is or does is never listed here (fail closed);
# a module that did both was split first (batch's publication step is in `publishing`, a host module). Discovery-only logic
# (which routes are tried, for how long) changes what a NEW conversion may find, never a game already converted: such a
# change reaches existing exports at their next reconversion, not through a stamp.
JUDGE_MODULES = frozenset((
    # A disc's digest, computed by several threads and remembered between scans: the same value as psx_disc's own (a test compares
    # them). It says which disc a file is; it puts nothing into a game.
    'disc_digests',
    # What a scan reads of one file, read once and forgotten with that file: the same answers, for a scan alone (outside it, it reads).
    'one_reading',
    # The identity of a source rebuilt from a game's own export (rom_from_export), for this process only: it says which game
    # a rebuilt archive stands for, once its pieces are proved; it puts nothing into a game.
    'recovered',
    # The label that tells apart editions of one game in the queue and in their executables' names (« A-Train (De) »), and
    # the Amiga's reader of it (language, chipset, video): they name files; they put nothing into a game.
    'editions', 'amiga_edition',
    # The same game in another file (an Amiga install packed again: another collection, another LHA tool, an .hdf of an .lha),
    # asked by the batch just before a build, and the Amiga's reader of it (its reports' recovery records): they decide what is
    # built; they put nothing into a game.
    'same_game', 'amiga_same_game',
    # Where the converter keeps other players' paths, one file per game (Arthur's go of 1 December 2026), and the readers
    # it binds in knowledge.py's place: the same record and rows for the same paths, checked the same way (a test
    # compares them before and after the migration). It locates and records; it puts nothing into a game.
    'imported_store',
    # Compares a receipt with the running converter's request and stamps: decides between current, upgrade and full
    # conversion. It is the judge itself; what it compares (the stamps, the request's values) is hashed elsewhere.
    'freshness',
    # Writes into a game's request what the per-game tables say of it: part of that judgement. The lookups are the machines'.
    'request_rows',
    # The queue: identifies each file, resolves its options, asks freshness, calls the machine's converter, writes the
    # report and the receipt. The values it resolves before the signature are part of the request (passes, frames, scan level
    # and the machine's budget at that level, options, title, cover). For an upgrade, or a quick check from shared or qualified
    # paths, it then replaces passes, frames and the level by the quick ones after the signature is computed: those runs only
    # recheck an export rebuilt from paths already learned, and their outcome is the judge's (a failure converts in full).
    # Which file is published and how is `publishing.stage_build` and `publish_build` (host).
    'batch',
    # The four scan levels and each machine's discovery budget (routes, passes, frames): how long discovery runs. The passes
    # and frames the batch resolves from them, and the machine's budget at the level converted (scan_levels.budget), are
    # request values: a budget change reconverts that machine's exports at that level.
    'scan_levels',
    # Reproducible pseudo-random controller routes for the long discovery scans (extended, thorough): which routes are
    # tried. Host inputs only; no guest memory or game code is patched.
    'random_routes',
    # Reads a finished report and says in words that every test route of the game is still or black (3 December 2026): it
    # changes no check and no game.
    'route_verdict',
    # Where the application, its data, preferences, caches and games live (never what a file holds): every input a
    # conversion reads through these paths is hashed by its content (listed files, ROM and firmware digests, knowledge).
    'paths',
    # The place of each loose file of the converter's data folder, and the move that put them there (1.20.0).
    'data_places',
    # Where a game's conversion report lives in its machine's folder (one folder per ROM identity, older title-based names
    # accepted) and the merge of duplicate folders (F-V11): it locates and moves report folders, never what a report or a game
    # holds.
    'report_folders',
    # Which machine a file belongs to when its extension is not enough (the playlists, the names several machines share) and the
    # known formats nobody reads, said with their reason (13 December 2026). It answers before the machines do and decides which of
    # them reads a file, never what a machine reads.
    'format_routing',
    # The commit of the public icon set and, for each machine, its file and SHA-256: which picture stands for a game that has
    # no cover. It is presentation, as a cover is (in no request either): adding or changing a machine's icon moves no stamp
    # and leaves earlier exports current. The code that fetches, draws and embeds it (machine_icons, artwork) is host.
    'machine_icon_pins',
    # A Neo Geo cartridge outside the catalogue (a ZIP holding one .neo, the loose files of a homebrew), prepared as the INPUT of a
    # conversion (17 December 2026): it reads the player's files, writes a plain NEO container in a scratch folder and hands it to
    # the Neo Geo conversion as a loose `.neo`. The container's regions are hashed as any cartridge's are; a game of the catalogue
    # never goes through it. It builds nothing into a game, so no Neo Geo stamp moves for it.
    'neogeo_homebrew',
    # Which release of NeoFree BIOS is accepted, by its identity, and whether it is offered (26 December 2026). The identity of the
    # system ROM a game is converted with is in that game's request already: another release moves no other game.
    'neogeo_neofree', 'gba_emibios',
    # Whether a file that comes with the converter is whole: the two free BIOSes above.
    'bundled_file',
))

# Modules hashed by value, not by code (compilation_inputs.value_fingerprint): they declare data and hold no logic
# (tests/test_stamp_isolation.py checks their shape). 'profile': the module that declares `SystemProfile`; each machine's
# stamp hashes the values its own profile resolves (a field at its own empty default is left out), so adding a field with
# an empty default moves no stamp, and a value one machine sets moves that machine's only. 'constants': the plain-data
# constants of the module only (its data types are hashed through the profile values that use them). Their behaviour
# lives in `systems/hooks.py` and `systems/lookup.py`, hashed as code.
VALUE_MODULES = {'retrorecomp.systems': 'profile', 'retrorecomp.systems.specs': 'constants'}

# Build (how a game is compiled) versus game: see docs/COMPILATION_LIBRARY.md.
# A build input chooses and drives the C toolchain (portable llvm-mingw or Visual
# Studio), or packs the finished executable (packing: UPX, which restores the
# same program in memory before it starts). It never decides which guest code a
# game runs. A change limited to build inputs rebuilds an export from the paths
# already learned, like a host change, because the executable is recompiled and
# rechecked on the quick routes.
BUILD_MODULES = frozenset(('toolchain', 'packing', 'scummvm_build',
                           # Retro-Anvil, the converter's own build kit: which compiler and tools (Zig aimed at glibc 2.28 on
                           # Linux, llvm-mingw on Windows) and the prebuilt SDL2 of the same settings.
                           'anvil',
                           # The local build target, the CMake target arguments, where a CMake build leaves its program,
                           # how the static SDL2 is built (its flags and install key) and how many compiler jobs run:
                           # how a game is compiled, never which guest code it runs.
                           'platforms'))

# Game stamps of the PREVIOUS release only, whose exports stay upgradable: the code that
# differed from today's was only how the game is built, and the exports were
# rebuilt and compared frame by frame with the new build before being listed
# (docs/COMPILATION_LIBRARY.md). A receipt with one of these stamps is never
# current: it is always rebuilt and rechecked, or converted in full.
# Backward compatibility is owed to the previous release only (decision of
# 28 October 2026): the table never holds an entry for a release older than
# that one, and a console whose previous-release game code really differs from
# today's has no entry either. A player coming from an older release reconverts.
# Release procedure: replace the entries with those of the release being left
# (one real receipt per console, proved build-only); never add them to the
# older ones. The table was empty in the tree of 1.6.0; the tree of 1.6.1 listed the stamps of 1.6.0; the tree of 1.6.2
# listed those of 1.6.1; the tree of 1.6.3 listed those of 1.6.2 (Master System, Game Gear, Game Boy and NES).
# The tree of 1.6.4 lists NONE (decision of the maintainer, 29 October 2026): 1.6.4 is a structural release, a full
# reconversion of every console. SDL 2.32.10 is linked into every game (`core.SDL_REV`) and the registry refactor moves
# every game stamp; on top of that six consoles change in their own way (the NES and CPS-1 quick-state bytes, the CPS-1
# graphics-RAM code, the Master System and Game Gear "functions" engine, the Game Boy writable-memory executor and
# counting, the X68000 payload paths), and the release procedure lists no console in that case. The game stamps of
# release 1.6.3 (tag v1.6.3, commit bb2aa95; Windows with Python 3.14.5, Linux with Python 3.13.5), computed for all nine
# consoles, are kept as evidence in docs/COMPILATION_LIBRARY.md ("Release 1.6.3 entries") and tests/test_legacy_compat.py,
# unlisted. Evidence and limits: docs/UPGRADES_HISTORY.md, "Exports of 1.6.3 in 1.6.4". Until 1.11.2 the X68000 could have
# no entry: its request carries an SDK stamp (`x68_sdk`) derived from the game stamp, which this mechanism did not recompute.
# Since the next release after 1.11.2 it derives it from the listed stamp (`legacy_identity` of its profile, used by
# `freshness.request_parts`), so an X68000 entry works like any other; none is listed yet (docs/UPGRADES.md, "Sharp X68000:
# the quick upgrade of an earlier release").
# 1.15.0 lists none: nearly every machine's games changed since 1.12.1 (smaller code, new host kit, fixes of the machines
# themselves), so every export of 1.12.x is converted in full, once (Arthur, 3 December 2026; docs/UPGRADES.md). The releases
# before it listed the previous release's stamps when a release moved them without changing what a game does (1.12.1: those
# of 1.12.0). An entry is a tuple: the Windows converter's stamp, then the Linux one's when it differs.
# 1.15.2 lists stamps of 1.15.1 (label v4: the same on Windows and Linux) for the machines whose game stamp moved while the
# game did not: the changed game files are how a game is built (the clang optimisation step, now on Linux too) or how a disc
# sheet is read (CDI/2352). Proof (docs/COMPILATION_LIBRARY.md, "Release 1.15.1 entries"): one real game per machine, built
# twice in one folder with this tree, once with the 1.15.1 versions of the changed game files: the same bytes, on Windows
# and on Linux.
LEGACY_GAME_STAMPS: dict[str, tuple[str, ...]] = {
    'gx400': ('0261e76cec2f154c0bfebfa353c0ef35dc466e5b5b1b790dc177ed7a11e5519b',),
    'konami/base': ('bcbd4dd34b564b609d6143cc4306efb5e98bcfad65c67654af165e78fe810f46',),
    'konami/rungun': ('ac85e5a9ad10e3218868dfa96355e42713d9b845f3131e81f9ba754e839f5948',),
    'konami/tmnt2': ('f1d75c40da8b34224bff803de573c35cc3950c27da798331d67af18bffb62c4e',),
    'konami/xmen': ('47dea62c4ed276592343277080c333e0fdcf02083717548c06d847ae8f931498',),
    'megacd': ('af60b862c005d8249212f208fd7492662a873c21aa4bc88ad352ac74f88e874b',),
    'pce': ('ba9548007e0b9927675f2530ea9298b69ff5aa91aca8e6efd107bc23c8edc598',),
    'pcecd': ('939608ae5cbc4b96098e6482e16b881d1911ae95fec6fb0307e0729c02f29260',),
    'psx': ('e99071e04a922438d0b0aa7c88d1eff84524041816a291c60edcd1eda3ef52f0',),
    'scummvm': ('ea4b2e46155f700fac132ef7c5b423fb34fc4eadc7d00badd12295529f04fa88',),
    'sys16': ('163594d36e1972d1aa77dca83033ed742594a0cd774c318da1f8ad50cccae5a3',),
    'sys18': ('214cf27b793f17f038c5deb3030afedabe74ccff003eb0a33bd2175fafb94693',),
    'sys24': ('d1224e6ef93c4f01e56daeb43f9267d0a36ccb39c7b6a3e116fd72d6611539ca',),
    'sys32': ('2543f6a4fe210988b14bdc5caf4c2b11f291e691d4bd64fdf0421cb2a1368f64',),
    'x68': ('c20fe31c34050c4a38640f83f0b820c593e192d8bf645e496dd49300e7c63649',),
    'xboard': ('0c9d82a5b79fd511b686418d8767271d54284103f11bc049dcd4b365105628b0',),
    'yboard': ('e762f8d2b64190a687538edc228fb48f9557410efaa915157f2c267fc6947dab',),
}
# Game stamps of a development build whose games are the same, for the machines no release has converted yet: the maintainer's own games keep
# their place. Never a release's (LEGACY_GAME_STAMPS). The Saturn's of 31 December 2026: Virtua Cop 2
# and Quake, whose native code the variables of the first file did not touch; then the games made with that search corrected. After
# both, only its profile named its cover sources.
DEVELOPMENT_GAME_STAMPS: dict[str, tuple[str, ...]] = {
    'saturn': ('46ed27468ce7c78c38ad361c6ae8ceead3d2fe582a710db3d88a2ec7f5d9bdda',
               '083d935d8991b5e1e3d11917b5ba928ec0787f4b3d8e86f0f668d05e5a5d3545',
               # main 114e34808: then only how a save is read again and told (native/saturn_machine/saturn_game.c, saturn_host.c) and a disc's own BIOS
               '3dab35935974e8c907d71f2a1728947a87983cfdb28912ac6451b218d8fb5cd7'),
    # The Amiga of 31 December 2026: then a sentence of the log, and where and how its saves are written and told (platform_io.h, save_read.h).
    'amiga': ('7ea2d48a66539ecc32d1468969670ac04b9eee0bf31881955587ad4ebcf29f32',),
    'amiga/chips': ('ed472c23bb16bd9557ca9debca658663a8c440e87e4ff67312436bb5a589e2b9',),
    'a1200': ('4865564fbc30eb26bef5a2cc3289119299eb0e2b5aad23ca465e4e27ac349021',),
    'a1200/chips': ('5df67b0b65231927a641608878d5d604654481a59256e0a5a1985f4d22943e35',),
}
# The same for the Windows converter only: on Linux these games really change (the Mega Drive, the Super Nintendo and the NES
# take the clang profile or link-time optimisation there since 1.15.2).
LEGACY_GAME_STAMPS_WINDOWS: dict[str, tuple[str, ...]] = {
    'md': ('a130b19ec1c2ad64a9acb6ec5a26ef880cea6ceabdf9d55d353bf3beb277e6e3',),
    'nes': ('678d861c6045900a5ef4dadd0ad44019798b063ce6753d820a35b3650576ced8',),
    'snes': ('9c1902105a64038f7b5950b9f2d6f82b908d2451ec572955515a0516e6490ad0',),
}

# Host (the player shell) versus game: see docs/UPGRADES.md. Host inputs draw
# the window, menus, options, bindings, on-screen text, fonts, filters, icons
# and notices, play sound out, and save preferences. The headless runs that
# discover and validate a game's code never use them; those go through each
# console's entry (launcher, main, runner), which stays on the game side. A
# change limited to host inputs upgrades an export without rediscovery.
# Everything not listed is game-side, so an unclassified input fails closed.
HOST_MODULES = frozenset((
    # Embedded artwork, box icons and Windows executable information.
    'artwork', 'cover_keyring', 'cover_references', 'cover_settings', 'cover_sources',
    'cover_titles', 'machine_icons', 'metadata', 'languages',
    # Placing the finished EXE beside the others, and the identity trailer appended to it (its bytes are part of the
    # published file: a change of its layout or SCHEMA rebuilds every export).
    'publishing', 'windows', 'export_identity',
    # Converter-only shells. branding.py held the Tk window's colours and wordmark: no module imports it since the window became
    # the Rust program, but it stays, unchanged, because every host stamp hashes it (removing it would mark every export stale).
    'branding', 'player_gamepad',
    # Player shells written as patches: the Game Boy platform layer on the host kit (1.6.3);
    # Mega Drive sound delivery.
    'gameboy_host', 'megadrive_audio',
    # The host kit's file list and its copy into a game project.
    'hostkit',
    # The notice text embedded in a game, built from the lists of its machine's profile.
    'notices'))
HOST_NATIVE = frozenset((
    # Paths below native/. Shared menu core, identical on every machine.
    'retro_menu.c', 'retro_menu.h', 'game_options.h', 'game_options_checks.c',
    'autofire.h', 'retro_keyboard.h',
    # On-screen text and fonts.
    'runtime_catalog.inc', 'runtime_i18n.h', 'language_checks.c', 'font6x10.h', 'font10x20.h',
    # Presentation filters, display settings and the window icon.
    'scale2x.h', 'scanlines.h', 'scanline_sdl.h', 'xbr_filter.h', 'xbr_sdl.h', 'xbr_checks.c',
    'display_settings.h', 'display_settings_checks.c', 'icon.c', 'icon.h', 'icon_checks.c',
    # Sound output after each machine's emulated mixer.
    'audio_filter.h', 'audio_cushion.h', 'audio_output.inc', 'audio_checks.c',
    'nes_audio_checks.c',
    'md_audio_loop.inc', 'md_audio_resample.inc',
    # Converter-only controller bridge (never linked into games).
    'player_gamepad.c',
    'neogeo_ui_test.c',
    # The host kit (docs/HOST_KIT.md): the shell shared by every console, and the adapter of each. Every file
    # below native/hostkit is host-side.
    'hostkit/hostkit.h', 'hostkit/hostkit_internal.h', 'hostkit/hostkit_session.h', 'hostkit/hostkit_home.h',
    # How the C compiler is called on Linux, whatever is built (toolchain.cmake_arguments).
    'cmake/build_common.cmake',
    'hostkit/shell/rrhk_audio.c', 'hostkit/shell/rrhk_events.c', 'hostkit/shell/rrhk_input.c',
    'hostkit/shell/rrhk_main.c', 'hostkit/shell/rrhk_menu.c', 'hostkit/shell/rrhk_options.c',
    'hostkit/shell/rrhk_pointer.c', 'hostkit/shell/rrhk_ring.c', 'hostkit/shell/rrhk_session.inc', 'hostkit/shell/rrhk_chat.inc',
    'hostkit/shell/rrhk_crt_shader.inc', 'hostkit/shell/rrhk_crts.inc', 'hostkit/shell/rrhk_lcd_sameboy.inc', 'hostkit/shell/rrhk_lcd_gbc.inc', 'hostkit/shell/rrhk_crt_hyllian.inc',
    'hostkit/shell/rrhk_mice.inc', 'hostkit/shell/rrhk_motion.inc',
    'hostkit/shell/rrhk_resume.inc', 'hostkit/shell/rrhk_restart.inc', 'hostkit/shell/rrhk_last_session.inc', 'hostkit/shell/rrhk_icon.inc', 'hostkit/shell/rrhk_script.inc', 'hostkit/shell/rrhk_wheel.inc', 'hostkit/shell/rrhk_light.inc', 'hostkit/shell/rrhk_place.inc', 'hostkit/shell/rrhk_flash.inc', 'hostkit/shell/rrhk_fit.inc', 'hostkit/shell/rrhk_help.inc', 'hostkit/shell/rrhk_padkeys.inc', 'hostkit/shell/rrhk_touch.inc', 'hostkit/shell/rrhk_profile_switch.inc', 'hostkit/shell/rrhk_heavy.inc', 'hostkit/shell/rrhk_refresh.inc', 'hostkit/shell/rrhk_rewind.inc', 'hostkit/shell/rrhk_shot.inc', 'hostkit/shell/rrhk_saves.inc', 'hostkit/shell/rrhk_pack.inc', 'hostkit/shell/rrhk_bundle.inc',
    'hostkit/shell/rrhk_timing.c',
    'hostkit/shell/rrhk_video.c',
    # (the adapters of the machines on the kit are added from their profiles below)
    'hostkit/adapters/rrhk_x68k.inc', 'hostkit/adapters/rrhk_computer.inc', 'hostkit/adapters/rrhk_amiga.inc',
    'hostkit/adapters/rrhk_amiga_cd.inc', 'hostkit/adapters/rrhk_amiga_keys.h',
    'hostkit/adapters/rrhk_atarist.inc', 'hostkit/adapters/rrhk_n64.inc', 'hostkit/adapters/rrhk_keypad.inc', 'hostkit/adapters/rrhk_pad_mouse.inc',
    'hostkit/adapters/rrhk_sprite_option.inc', 'hostkit/adapters/rrhk_save_held.inc', 'hostkit/adapters/rrhk_start_hint.inc',
    # The Amstrad CPC's (in development, its adapter to come): the boot key sequence player and its key table.
    'hostkit/adapters/rrhk_boot_keys.h', 'hostkit/adapters/rrhk_cpc_keys.h')) | frozenset('hostkit/' + profile.host_adapter for profile in ALL_PROFILES
                                                    if profile.host_adapter)
# The word tables of the machines' adapters (tools/build_languages.word_file): host, owned by the machines that include them.
HOST_NATIVE_PREFIXES = ('hostkit/words/',)
# No file outside the prefixes below is a host input any more: THIRD_PARTY_NOTICES.md, the complete public list of the converter
# distribution, is embedded in no game since 1.7.3 (each game embeds the notices of its own components, notices.py).
HOST_FILES = frozenset()
HOST_PREFIXES = ('licenses/', 'assets/Retro-Recomp-icon-', 'assets/Retro-Recomp.ico',
                 'assets/Retro-Recomp-cartridge-256.png', 'assets/Retro-Recomp-cartridge.ico',
                 'assets/tag-shooting.png')


# How a listed file is hashed. Text is hashed with its line ends normalised
# (CRLF becomes LF), so a Windows working tree, `git archive` and Linux agree;
# `.gitattributes` also pins LF for these types. Binary files are hashed as is.
# A listed file whose type is in neither set is an error: classify it here.
TEXT_SUFFIXES = frozenset(('.c', '.cmake', '.cpp', '.def', '.h', '.hpp', '.inc', '.json', '.md', '.py', '.rc', '.toml', '.txt'))
BINARY_SUFFIXES = frozenset(('.gz', '.ico', '.otf', '.png', '.profdata', '.xz'))
# Text files whose exact bytes are pinned by a checksum (-text in .gitattributes).
RAW_FILES = frozenset(('native/saturn_machine/patches/01-word-lanes.patch', 'native/saturn_machine/patches/02-sh2-dma.patch', 'native/saturn_machine/patches/03-machine-state.patch', 'native/saturn_machine/patches/04-converter.patch', 'native/saturn_machine/patches/05-sh2-core-word-lanes.patch', 'native/saturn_machine/patches/06-boot-video-state.patch', 'native/saturn_machine/patches/07-vdp1-list.patch', 'native/saturn_machine/patches/08-scu-bus-wait.patch', 'native/saturn_machine/patches/09-vdp1-late-change.patch', 'native/saturn_machine/patches/10-vdp1-time-and-manual-dma.patch', 'native/saturn_machine/patches/11-learn-programs.patch', 'native/saturn_machine/patches/12-picture-bands.patch', 'native/saturn_machine/patches/13-longer-evidence.patch', 'native/saturn_machine/patches/14-cheaper-episodes.patch', 'native/saturn_machine/patches/17-slice-at-event.patch', 'native/saturn_machine/patches/18-colour-coefficients.patch', 'native/saturn_machine/patches/19-native-check.patch', 'native/saturn_machine/patches/20-copies-in-a-row.patch', 'native/saturn_machine/patches/22-linux-fibers.patch', 'native/saturn_machine/patches/23-disc-start.patch', 'native/saturn_machine/patches/24-firmware-boot.patch', 'native/saturn_machine/patches/25-scsp-timers.patch', 'native/saturn_machine/patches/26-console-area.patch', 'native/saturn_machine/patches/27-dmac-device-refusal.patch', 'native/saturn_machine/patches/28-high-resolution.patch', 'native/saturn_machine/patches/29-scsp-zero-source.patch',
                       'native/saturn_machine/patches/30-dmac-16-byte-units.patch', 'native/saturn_machine/patches/31-standby-registers.patch', 'native/saturn_machine/patches/32-standby-end.patch',
                       'native/saturn_machine/patches/33-erase-area.patch', 'native/saturn_machine/patches/34-cell-scroll.patch', 'native/saturn_machine/patches/35-cell-scroll-corrections.patch', 'native/saturn_machine/patches/36-sh2-signals.patch',
                       'native/saturn_machine/patches/37-vdp1-change-of-field.patch', 'native/saturn_machine/patches/38-reserved-reads.patch', 'native/saturn_machine/patches/39-external-media.patch',
                       'native/saturn_machine/patches/40-loop-entries.patch', 'native/saturn_machine/patches/41-callers-wait.patch',
                       'native/saturn_machine/patches/42-switch-tables.patch',
                       'native/saturn_machine/patches/43-put-sectors.patch',
                       'native/saturn_machine/patches/44-two-rotations.patch',
                       'native/saturn_machine/patches/45-fine-picture.patch',
                       'native/saturn_machine/patches/46-pass-sectors.patch',
                       'native/saturn_machine/patches/47-vertex-range.patch',
                       'native/saturn_machine/patches/48-data-seek.patch',
                       'native/saturn_machine/patches/49-old-cache-line.patch',
                       'native/saturn_machine/patches/50-high-resolution-rules.patch',
                       'native/saturn_machine/patches/51-match-digest.patch',
                       'native/saturn_machine/patches/52-sound-check.patch',
                       'native/saturn_machine/patches/53-copy-room.patch',
                       'native/saturn_machine/patches/54-far-sprites.patch',
                       'native/saturn_machine/patches/55-cached-wait.patch',
                       'native/saturn_machine/patches/56-own-words.patch',
                       'native/saturn_machine/patches/57-byte-accesses.patch',
                       'native/saturn_machine/patches/58-address-mirrors.patch',
                       'native/saturn_machine/patches/59-start-stacks.patch',
                       'native/saturn_machine/patches/60-rom-writes.patch',
                       'native/saturn_machine/patches/61-lost-sound-processor.patch',
                       'native/saturn_machine/patches/62-vdp2-memory-code.patch',
                       'native/saturn_machine/patches/63-special-colour-calculation.patch',
                       'native/saturn_machine/patches/64-word-sprites-high-resolution.patch',
                       'native/saturn_machine/patches/65-rotated-frame-buffer.patch',
                       'native/saturn_machine/patches/66-own-words-by-line.patch',
                       'native/saturn_machine/patches/67-sound-started-again.patch',
                       'native/saturn_machine/patches/68-pads-after-the-blank.patch',
                       'native/saturn_machine/patches/69-noise-voices.patch',
                       'native/saturn_machine/patches/70-silent-voices.patch',
                       'native/saturn_machine/patches/71-line-windows.patch',
                       'native/saturn_machine/patches/72-sprite-layer-window.patch',
                       'native/saturn_machine/patches/73-line-colour-by-dot.patch',
                       'native/saturn_machine/patches/74-screens-without-room.patch',
                       'native/saturn_machine/patches/75-lost-sound-counted.patch',
                       'native/saturn_machine/patches/76-dsp-next-address.patch',
                       'native/saturn_machine/patches/77-light-gun.patch',
                       'assets/neogeo-catalogue.json', 'assets/cps1-catalogue.json', 'assets/cps2-catalogue.json', 'assets/konami-catalogue.json', 'assets/gx400-catalogue.json', 'assets/mitchell-catalogue.json',
                       'assets/sys16-catalogue.json', 'assets/sys18-catalogue.json', 'assets/sys32-catalogue.json', 'assets/xboard-catalogue.json', 'assets/yboard-catalogue.json', 'assets/sys24-catalogue.json',
                       # The ScummVM patch is applied byte for byte (-text) and the GPL text is pinned LF (.gitattributes).
                       'native/scummvm/patches/0001-retrorecomp-pack-launch-nodialog.patch',
                       'native/scummvm/patches/0002-retrorecomp-options-page.patch', 'native/scummvm/patches/0003-retrorecomp-theme-colours.patch',
                       'native/scummvm/patches/0004-retrorecomp-crt-looks.patch', 'native/scummvm/patches/0005-retrorecomp-game-profiles.patch',
                       'native/scummvm/patches/0006-retrorecomp-screen-effect-row.patch', 'native/scummvm/patches/0007-retrorecomp-crt-light.patch', 'native/scummvm/patches/0008-retrorecomp-settings-switch-row.patch', 'native/scummvm/patches/0009-retrorecomp-f3-looks.patch', 'native/scummvm/patches/0010-retrorecomp-style-order.patch', 'native/scummvm/patches/0011-retrorecomp-utf8-code-page.patch', 'native/scummvm/LICENSE',
                       # Debian's libmad security patches, pinned by their SHA-256 in scummvm_build.LIBMAD_PATCHES.
                       'native/scummvm/libmad/md_size.diff', 'native/scummvm/libmad/length-check.patch'))

# Sliced files (stamps after 1.15.0, P2; Arthur, 7 December 2026): the arcade catalogues. A sliced file is in no machine's
# stamp: each game's request hashes the record of its own set instead (`catalogue_record`: its row, its parent's, the table
# entries they name; the profile's `request_identity` puts it in as `catalogue`), so a set added to a catalogue, or another
# set's row changed, moves no other set. The file is still bundled, byte-pinned (RAW_FILES, `catalogue_pins`) and checked when
# it is read. tests/test_sliced_files.py checks the records; tests/test_stamp_growth.py appends a set to each catalogue.
SLICED_FILES = frozenset(name for name in RAW_FILES if name.endswith('-catalogue.json'))

# Tracked files deliberately in no stamp: stamp_exclusions.py (an interface module, like this one).
from .stamp_exclusions import NOT_INPUTS  # noqa: E402,F401

# The manifest: module names ('retrorecomp.x') and file paths below the bundle root,
# with the consoles that own each. A key is ALL, a tuple of console ids, or a name resolved from the profiles:
# 'family:rr16', 'family:host_kit', 'family:m68000', 'family:shell' (what the profiles declare: quick-state family, host-kit
# adapter, CPUs, the common player shell) and 'shares:<group>' (the machines whose profile lists the group in
# `stamp_groups`); a tuple may also mix console ids with those names (their union). A native file is owned by the machines
# whose build compiles, includes or reads it (tests/test_stamp_isolation.py derives that from the build lists and the
# includes and checks both ways). A machine joins a
# shared group by saying so in its profile, not by an edit here; its own files are one more tuple key.
# The machines built on the common player shell: every machine but a standalone player (`standalone_player`, ScummVM).
SHELL_FAMILY = tuple(profile.id for profile in ALL_PROFILES if not profile.standalone_player)
_FAMILIES = {'family:rr16': RR16_FAMILY, 'family:host_kit': HOST_KIT_FAMILY, 'family:m68000': M68000_FAMILY,
             'family:shell': SHELL_FAMILY}
# The machines whose game saves through native/cart_save.c.
CART_SAVES = ('md', 'snes', 'pce', 'pcecd', 'msx', 'msx2', 'msx2plus', 'sms', 'gg', 'megacd', 's32x', 'cdi', 'cd32', 'cdtv', 'shares:arcade_player')
# The names of the shared groups the manifest defines (a profile's `stamp_groups` must name some of them).
SHARED_GROUPS = set()


def _resolve(entries: dict) -> dict:
    """The manifest with every key an owner tuple. Groups with the same owners are merged, and what the profiles
    state alone is added: each machine's host-kit adapter file, (unless listed) its profile module, and the notice files its
    games embed (`SystemProfile.declared_notice_files`: a notice is owned by the machines that declare it, and by no other)."""
    resolved: dict = {}

    def add(owners, names):
        if owners:
            resolved[owners] = tuple(sorted({*resolved.get(owners, ()), *names}))

    def expand(key) -> tuple:
        if key in _FAMILIES:
            return _FAMILIES[key]
        if key.startswith('shares:'):
            SHARED_GROUPS.add(key.partition(':')[2])
            return sharing(key.partition(':')[2])
        raise ValueError('Unknown manifest key: ' + repr(key))

    order = [profile.id for profile in ALL_PROFILES]
    for key, names in entries.items():
        if key == ALL:
            owners = key
        elif isinstance(key, tuple) and any(':' in part for part in key):
            # A union of console ids and family or group names: in registration order.
            members = {member for part in key for member in ((part,) if ':' not in part else expand(part))}
            # A stamp unit ('machine/unit') is kept, after its machine's place in the registration order.
            owners = tuple(sorted(members, key=lambda member: (order.index(member.partition('/')[0])
                                                               if member.partition('/')[0] in order else len(order), member)))
        elif isinstance(key, tuple):
            owners = key
        else:
            owners = expand(key)
        resolved[owners] = tuple(sorted({*resolved.get(owners, ()), *names}))
    listed = {name for names in resolved.values() for name in names}
    adapters: dict = {}
    modules: dict = {}
    notices: dict = {}
    for profile in ALL_PROFILES:
        if profile.host_adapter:
            adapters.setdefault('native/hostkit/' + profile.host_adapter, []).append(profile.id)
        module = type(profile).__module__
        if module.startswith('retrorecomp.') and module not in listed:
            modules.setdefault(module, []).append(profile.id)
        for name in profile.declared_notice_files:
            notices.setdefault(name, []).append(profile.id)
    for name, owners in (*adapters.items(), *modules.items(), *notices.items()):
        if name not in listed:
            add(tuple(owners), (name,))
    return resolved



# The groups several machines own. The files one machine owns alone are in its own file, machine_inputs/inputs_<machine>.py.
SHARED_INPUTS = {
    # (No licence file is listed below: the notices a game embeds come from the profiles, see _resolve.)
    ALL: (
        'assets/Retro-Recomp-cartridge-256.png',
        'assets/Retro-Recomp-cartridge.ico',
        'assets/Retro-Recomp-icon-128.png',
        'assets/Retro-Recomp-icon-16.png',
        'assets/Retro-Recomp-icon-20.png',
        'assets/Retro-Recomp-icon-24.png',
        'assets/Retro-Recomp-icon-256.png',
        'assets/Retro-Recomp-icon-32.png',
        'assets/Retro-Recomp-icon-40.png',
        'assets/Retro-Recomp-icon-48.png',
        'assets/Retro-Recomp-icon-64.png',
        'assets/Retro-Recomp.ico',
        'assets/tag-shooting.png',
        'native/cmake/build_common.cmake',
        'native/hostkit/hostkit.h',
        'native/hostkit/hostkit_internal.h',
        'native/hostkit/hostkit_session.h',
        'native/hostkit/hostkit_home.h',
        'native/hostkit/shell/rrhk_audio.c',
        'native/hostkit/shell/rrhk_input.c',
        'native/hostkit/shell/rrhk_ring.c',
        'native/hostkit/shell/rrhk_session.inc',
        'native/hostkit/shell/rrhk_resume.inc',
        'native/hostkit/shell/rrhk_last_session.inc',
        'native/hostkit/shell/rrhk_restart.inc',
        'native/hostkit/shell/rrhk_script.inc',
        'native/hostkit/shell/rrhk_wheel.inc',
        'native/hostkit/shell/rrhk_light.inc',
        'native/hostkit/shell/rrhk_place.inc',
        'native/hostkit/shell/rrhk_flash.inc',
        'native/hostkit/shell/rrhk_padkeys.inc',
        'native/hostkit/shell/rrhk_touch.inc',
        'native/hostkit/shell/rrhk_profile_switch.inc',
        'native/hostkit/shell/rrhk_heavy.inc',
        'native/hostkit/shell/rrhk_refresh.inc',
        'native/hostkit/shell/rrhk_rewind.inc',
        'native/hostkit/shell/rrhk_shot.inc',
        'native/hostkit/shell/rrhk_bundle.inc',
        'native/hostkit/shell/rrhk_fit.inc',
        'native/hostkit/shell/rrhk_help.inc',
        'native/hostkit/shell/rrhk_saves.inc',
        'native/hostkit/shell/rrhk_pack.inc',
        'native/hostkit/shell/rrhk_icon.inc',
        'native/hostkit/shell/rrhk_chat.inc',
        'native/hostkit/shell/rrhk_crt_shader.inc',
        'native/hostkit/shell/rrhk_crts.inc',
        'native/hostkit/shell/rrhk_lcd_sameboy.inc',
        'native/hostkit/shell/rrhk_lcd_gbc.inc',
        'native/hostkit/shell/rrhk_crt_hyllian.inc',
        'native/hostkit/shell/rrhk_mice.inc',
        'native/hostkit/shell/rrhk_motion.inc',
        'native/hostkit/shell/rrhk_timing.c',
        'native/audio_checks.c',
        'native/audio_cushion.h',
        'native/audio_filter.h',
        'native/autofire.h',
        'native/display_settings.h',
        'native/display_settings_checks.c',
        'native/font10x20.h',
        'native/font6x10.h',
        'native/game_options_checks.c',
        'native/icon.c',
        'native/icon.h',
        'native/icon_checks.c',
        'native/language_checks.c',
        'native/player_gamepad.c',
        'native/retro_keyboard.h',
        'native/retro_menu.c',
        'native/retro_menu.h',
        'native/runtime_catalog.inc',
        'native/runtime_i18n.h',
        'native/scale2x.h',
        'native/scanline_sdl.h',
        'native/scanlines.h',
        'native/xbr_checks.c',
        'native/xbr_filter.h',
        'native/xbr_sdl.h',
        'retrorecomp.artwork',
        'retrorecomp.branding',
        'retrorecomp.conversion_common',
        'retrorecomp.core',
        'retrorecomp.cover_keyring',
        'retrorecomp.cover_references',
        'retrorecomp.cover_settings',
        'retrorecomp.cover_sources',
        'retrorecomp.cover_titles',
        'retrorecomp.feedback',
        'retrorecomp.knowledge',
        'retrorecomp.languages',
        'retrorecomp.library',
        'retrorecomp.machine_icons',
        'retrorecomp.metadata',
        'retrorecomp.notices',
        'retrorecomp.packing',
        'retrorecomp.path_profiles',
        'retrorecomp.platforms',
        'retrorecomp.player_gamepad',
        'retrorecomp.export_identity',
        'retrorecomp.publishing',
        'retrorecomp.resources',
        'retrorecomp.systems',
        'retrorecomp.systems.hooks',
        'retrorecomp.systems.lookup',
        'retrorecomp.systems.specs',
        'retrorecomp.toolchain',
        'retrorecomp.anvil',
        'retrorecomp.windows',
    ),
    # The runtime pieces every game built on the common player shell links (the shell's own files include them: rrhk_video.c
    # console16_video.h, rrhk_main.c embedded_resources.h and runtime_feedback_sdl.h; feedback.stage copies the recorder and
    # platform_io). Owned by every machine but a standalone player (`standalone_player`: Adventure, ScummVM), which compiles
    # no player shell. Game role.
    'family:shell': (
        # Host files of the player shell that ScummVM, a standalone player, never compiles nor copies (it takes the CRT looks,
        # the scanlines, the profile switch and an excerpt of rrhk_input.c, scummvm_build.KIT_FILES and its neighbours: those
        # stay with every machine, with what rrhk_input.c includes). Host role (HOST_NATIVE).
        'native/game_options.h',
        'native/hostkit/shell/rrhk_events.c',
        'native/hostkit/shell/rrhk_main.c',
        'native/hostkit/shell/rrhk_menu.c',
        'native/hostkit/shell/rrhk_options.c',
        'native/hostkit/shell/rrhk_pointer.c',
        'native/hostkit/shell/rrhk_video.c',
        'native/console16_video.h',
        'native/embedded_resources.h',
        'native/platform_io.c',
        'native/runtime_feedback.c',
        'native/runtime_feedback.h',
        'native/runtime_feedback_sdl.h',
    ),
    # The platform's file and folder helpers: every machine on the shell, and ScummVM, which takes an excerpt of rrhk_input.c (the
    # controller settings' lines, scummvm_build.KIT_EXCERPT_SOURCE) that includes it. Game role.
    ('family:shell', 'scummvm'): (
        'native/platform_io.h',
    ),
    # The quick-state envelope and its byte helpers (gamestate.inc and lightphaser.c on the Master System and Game Gear, the
    # chain's state files, the Game Boy Advance's player). Game role.
    ('shares:z80_main', 'gba'): (
        'native/gamestate.h',
        'native/state_envelope.h',
        'native/state_io.h',
    ),
    # The planar row helpers of the Master System's mode 4 (video_mode4.inc) and of the 16-bit build (console16 copies it for
    # the Mega Drive and the Super Nintendo; snes_ppu_cache.inc includes it). Game role.
    ('md', 'snes', 'sms', 'gg', 's32x'): (
        'native/planar_rows.h',
    ),
    # The engine, the runtime parts and the tools of the two Game Boy machines (the Color is a variant of the same modules).
    'shares:gameboy': (
        'retrorecomp.gameboy_color_hardware',
        'native/gb_digest.h',
        'native/gb_link.h',
        'native/gb_ppu_object_span.h',
        'native/gb_machine_state.h',
        'native/gb_ram_helpers.h',
        'native/gb_frame_trace.h',
        'native/gb_tick_fast.h',
        'retrorecomp.gameboy',
        'retrorecomp.gameboy_boundary',
        'retrorecomp.gameboy_build',
        'retrorecomp.gameboy_coverage',
        'retrorecomp.gameboy_cartridge',
        'retrorecomp.gameboy_delivery',
        'retrorecomp.gameboy_hardware',
        'retrorecomp.gameboy_host',
        'retrorecomp.gameboy_pgo',
        'retrorecomp.gameboy_runtime',
    ),
    # The cartridge save file the machines with a battery or a backup unit share (the format of each is in its own *_battery.c /
    # pce_backup.c / msx_sram.c). Game role.
    CART_SAVES: (
        'native/cart_save.c',
        'native/cart_save.h',
    ),
    # The Mega Drive, and the Sega 32X whose Mega Drive half is staged by the same modules (s32x_build.py). Game role.
    ('md', 's32x'): (
        'native/md_audio_loop.inc',
        'native/md_audio_mix.h',
        'native/md_audio_resample.inc',
        'native/md_backend.c',
        'native/md_battery.c',
        'native/md_battery.h',
        'native/md_bus_scheduler.h',
        'native/md_cart.h',
        'native/md_cart.inc',
        'native/md_eeprom.h',
        'native/md_native_steps.h',
        'native/md_portable_state.inc',
        'native/md_step_dispatch.c',
        'native/md_vdp_dma.h',
        'native/md_vdp_dma.inc',
        'native/md_vdp_fifo.h',
        'native/md_vdp_fifo.inc',
        'native/md_vdp_pixels.inc',
        'native/md_vdp_read.h',
        'native/md_vdp_read.inc',
        'native/md_ym_timers.h',
        'native/md_z80_bus.inc',
        'native/md_z80_native.h',
        'native/md_z80_runtime.c',
        'retrorecomp.megadrive',
        'retrorecomp.megadrive_audio',
        'retrorecomp.megadrive_bus',
        'retrorecomp.megadrive_bus_rules',
        'retrorecomp.megadrive_cart',
        'retrorecomp.megadrive_codegen',
        'retrorecomp.megadrive_dma',
        'retrorecomp.megadrive_evidence',
        'retrorecomp.megadrive_fifo',
        'retrorecomp.megadrive_hardware',
        'retrorecomp.megadrive_memory',
        'retrorecomp.megadrive_multitap',
        'retrorecomp.megadrive_read',
        'retrorecomp.megadrive_rollback',
        'retrorecomp.megadrive_rom',
        'retrorecomp.megadrive_runtime',
        'retrorecomp.megadrive_sram',
        'retrorecomp.megadrive_static',
        'retrorecomp.megadrive_video',
    ),
    # The Mega Drive and Super Nintendo converter with its main loop, its build and its quick states, their two profiles (the 32X plays the Mega
    # Drive's routes and reads its pad), and what the two cartridge readers share (the identity record, reading a file or a ZIP); each one's
    # header rules are its own (`megadrive_rom`, `snes_rom`). Game role.
    ('md', 'snes', 's32x'): (
        'native/console16_main.c',
        'retrorecomp.cartridge16',
        'retrorecomp.console16',
        'retrorecomp.console16_optimization',
        'retrorecomp.console16_state',
        'retrorecomp.systems.console16',
    ),
    # The fetching of files one by one from a pinned revision (sh2_core, sys32_mame, zxs_roms, cpc_roms). Game role.
    ('s32x', 'sys32', 'zxs', 'cpc'): (
        'retrorecomp.pinned_files',
    ),
    # The Commodore Amiga (experimental since 1.7.0): its converter modules, the WHDLoad resload layer
    # (MIT, our own), the vAmiga machine session (MPL-2.0 engine, patched at build time by amiga_vamiga) and its host-kit
    # adapter (host role: it is in HOST_NATIVE above). The profile module comes from the profile; the CPU chain, the
    # observed-code generator and the computer adapters it shares are named by its stamp_groups. The licence of the engine
    # is listed here, not under every console (that would move every host stamp).
    ('amiga', 'a1200'): (
        'native/amiga_machine/CMakeLists.txt',
        'native/amiga_machine/amiga_disk_wait.h',
        'native/amiga_machine/amiga_disksave.h',
        'native/amiga_machine/amiga_player.c',
        'native/amiga_machine/amiga_image_fits.h',
        'native/amiga_machine/amiga_match_saves.h',
        'native/amiga_machine/amiga_savefile.h',
        'native/amiga_machine/amiga_session.cpp',
        'native/amiga_machine/amiga_two_cores.h',
        'native/amiga_machine/moira_map.cpp',
        'native/amiga_whdload/rr_decrunch.c',
        'native/amiga_whdload/rr_decrunch.h',
        'native/amiga_whdload/rr_resload.c',
        'native/amiga_whdload/rr_resload.h',
        'native/hostkit/adapters/rrhk_amiga.inc',
        'native/hostkit/words/amiga.inc',
        'retrorecomp.amiga',
        'retrorecomp.amiga_conversion',
        'retrorecomp.a1200_knowledge',
        'retrorecomp.amiga_disk',
        'retrorecomp.amiga_dms',
        'retrorecomp.amiga_floppy',
        'retrorecomp.amiga_knowledge',
        'retrorecomp.amiga_hdf',
        'retrorecomp.amiga_lha',
        'retrorecomp.amiga_media',
        'retrorecomp.amiga_whdload',
    ),
    # The MSX (experimental from 1.7.3): its converter modules (the cartridge reader, the C-BIOS pin, the build and the conversion),
    # the machine (TMS9918A, AY-3-8910, PPI, slots, mappers, SCC: our own C), the glue of the banked Z80 chain, the player, the
    # native and reference runners the conversion builds to learn and compare, C-BIOS's notice and the host-kit adapter (host
    # role: in HOST_NATIVE above). The profile module comes from the profile; the Z80 chain and the computer adapter come from
    # stamp_groups.
    # The MSX2 (stage 6) is the same machine with the V9938, the memory mapper and the clock: both profiles own every file.
    ('msx', 'msx2', 'msx2plus'): (
        # MSX-MUSIC, the YM2413 on emu2413 (vendored unmodified, MIT; its provenance in revision.json): staged and compiled into an
        # MSX2+ program and into an MSX or MSX2 one whose cartridge plays it (msx_build.MUSIC_FILES).
        'native/msx_machine/emu2413/emu2413.c',
        'native/msx_machine/emu2413/emu2413.h',
        'native/msx_machine/emu2413/revision.json',
        'native/msx_machine/msx_music.c',
        'native/msx_machine/msx_music.h',
        'native/msx_machine/msx_opll_state.inc',
        'native/hostkit/adapters/rrhk_msx.inc',
        'native/hostkit/words/msx.inc',
        'native/msx_machine/msx_cart.c',
        'native/msx_machine/msx_glue.inc',
        'native/msx_machine/msx_machine.c',
        'native/msx_machine/msx_machine.h',
        'native/msx_machine/msx_msx2.c',
        'native/msx_machine/msx_native_main.c',
        'native/msx_machine/msx_player.c',
        'native/msx_machine/msx_psg.c',
        'native/msx_machine/msx_reference_main.c',
        'native/msx_machine/msx_fdc.c',
        'native/msx_machine/msx_fdc.h',
        'native/msx_machine/msx_sram.c',
        'native/msx_machine/msx_sram.h',
        'native/msx_machine/msx_headless.inc',
        'native/msx_machine/msx_route.inc',
        # The disk-request rule (G9): machine-neutral, the MSX2+ its first user; the X68000 and the Atari ST keep their own for now.
        'native/media_request.h',
        'native/msx_machine/msx_state.c',
        'native/msx_machine/msx_state_file.inc',
        'native/msx_machine/msx_snapshot.inc',
        'native/msx_machine/msx_v9938.c',
        'native/msx_machine/msx_v9938_cmd.c',
        'native/msx_machine/msx_v9938_draw.c',
        'retrorecomp.msx_build',
        'retrorecomp.msx_cbios',
        'retrorecomp.msx_conversion',
        'retrorecomp.msx_disk',
        'retrorecomp.msx_knowledge', 'retrorecomp.msx2plus_knowledge',
        'retrorecomp.msx_rom',
        'retrorecomp.msx_routes',
    ),
    # The M3U that lists the disks of one game, read once for the computers that take one.
    ('atarist', 'c64', 'msx', 'msx2', 'msx2plus', 'x68'): (
        'retrorecomp.disk_playlist',
    ),
    # The walk of a player's own record, shared by the two 68000 computers that keep one.
    # The driver of the qualified 68000 decoder tool (m68k_observed.build_decoder): the X68000 and the Atari ST build theirs from
    # it, and the words it counts become the game's opcode_lengths.h. Game role.
    ('x68', 'atarist'): (
        'native/x68000_native/decode.c',
    ),
    ('amiga', 'atarist'): (
    ),
    # The libretro frontend's Vulkan side (1.7.7): moved out of the Nintendo 64's session, shared with the PlayStation's Vulkan
    # renderer.
    ('n64', 'psx'): (
        'native/libretro_vulkan_host.c',
        'native/libretro_vulkan_host.h',
    ),
    # The CPS-1 family: the CPS-2 is built from the same board model, host and pipeline, so both own these files.
    ('cps1', 'cps2'): (
        'retrorecomp.cps2',
        'retrorecomp.cps2_catalogue',
        'retrorecomp.cps2_crypt',
        'retrorecomp.cps2_tables',
        'native/cps1_cps2_board.inc',
        'native/cps1_host.c',
        'native/cps1_host.h',
        'native/cps1_m68kconf.h',
        'native/cps1_machine.c',
        'native/cps1_machine.h',
        'native/cps1_main.c',
        'native/cps1_native.c',
        'native/cps1_native.h',
        'native/cps1_persistence.c',
        'native/cps1_persistence.h',
        'native/cps1_probe.c',
        'native/cps1_qsound.c',
        'native/cps1_qsound.h',
        'native/cps1_z80_native.h',
        'retrorecomp.cps1',
        'retrorecomp.cps1_catalogue',
        'retrorecomp.cps1_board',
        'retrorecomp.cps1_build',
        'retrorecomp.cps1_codegen',
        'retrorecomp.cps1_conversion',
        'retrorecomp.cps1_knowledge',
        'retrorecomp.cps1_qsound',
    ),
    # The YM2151 (ymfm) wrapper of the Capcom boards, read by the Konami ones, the Sega System 16 and 18 and the X Board too.
    ('cps1', 'cps2', 'gx400', 'konami', 'sys16', 'sys18', 'sys24', 'xboard', 'yboard'): (
        'native/cps1_opm.cpp',
        'native/cps1_opm.h',
    ),
    # The record of one set of an arcade catalogue (its row, its parent's, the table entries they name), hashed in the request of
    # each game of the machines that read a catalogue (SLICED_FILES).
    ('ng', 'cps1', 'cps2', 'konami', 'gx400', 'mitchell', 'sys16', 'sys18', 'sys24', 'sys32', 'xboard', 'yboard'): (
        'retrorecomp.catalogue_record',
    ),
    # The arcade romset reader and the reading of a catalogue, shared by the Capcom boards, the Konami ones, the Sega System 16, 18 and 32 and the X Board.
    ('cps1', 'cps2', 'gx400', 'konami', 'mitchell', 'sys16', 'sys18', 'sys24', 'sys32', 'xboard', 'yboard'): (
        'retrorecomp.capcom_catalogue',
        'retrorecomp.capcom_sets',
    ),
    # The 93C46 serial EEPROM: the Capcom boards', the System 32's and Mitchell's.
    ('cps1', 'cps2', 'mitchell', 'sys32'): (
        'native/cps1_eeprom.c',
        'native/cps1_eeprom.h',
    ),
    # The MSM6295 and the Kabuki decryption of the Capcom boards: Mitchell's board has both.
    ('cps1', 'cps2', 'mitchell'): (
        'native/cps1_oki.c',
        'native/cps1_oki.h',
        'retrorecomp.cps1_kabuki',
    ),
    # The encrypted processors of Sega's boards (docs/SEGA_SYSTEM16.md): neutral, a board that takes one adds its id.
    # A set without its key file, rebuilt from its own game (1.20.0): what its processor executes, taken from that game. Read by the romset
    # readers and the decryptions of the encrypted boards; the CPS-1 owns the CPS-2's reader and decryption (one pipeline, cps1_conversion).
    ('cps1', 'cps2', 'sys16', 'sys18', 'sys24', 'xboard'): (
        'retrorecomp.taken_keys',
    ),
    ('sys16', 'sys18', 'sys24', 'xboard'): (
        'native/sega_arcade/decrypt_tool.c',
        'native/sega_arcade/fd1089.c',
        'native/sega_arcade/fd1089.h',
        'native/sega_arcade/fd1094.c',
        'native/sega_arcade/fd1094.h',
        'native/sega_arcade/mc8123.c',
        'native/sega_arcade/mc8123.h',
        'retrorecomp.sega_decrypt',
        'native/sega_arcade/sega_encrypted_68000.h',
    ),
    # The Sega System 16 and System 18 (experimental, docs/SEGA_SYSTEM16.md): the catalogues and the romset reader. The profiles of both
    # machines and the reader share one module, so both own the two catalogues.
    ('sys16', 'sys18'): (
        'retrorecomp.sys16',
        'retrorecomp.sys16_catalogue',
        'retrorecomp.sys18_catalogue',
        'native/sega_arcade/sega_315_5195.c',
        'native/sega_arcade/sega_315_5195.h',
        # The i8751 (docs/SEGA_SYSTEM16.md): neutral, a board that takes it adds its id.
        'native/mcs51/mcs51.c',
        'native/mcs51/mcs51.h',
        'retrorecomp.sys16_project',
        'native/sys16_board.c',
        'native/sys16_core.inc',
        'native/sys16_machine.h',
        'native/sys16_bat.h',
        'native/sys18_guns.h',
    ),
    # The neutral chips of the arcade boards (docs/SEGA_SYSTEM16.md, « The shared chips »). A machine that takes one adds its id here.
    ('konami/base', 'sys16'): (
        'native/upd7759/upd7759.c',
        'native/upd7759/upd7759.h',
    ),
    # The YM2151's sources, and the corrections of ymfm's text its sister modules of the YM3438 (ym_opn) and of the YM2413 (ym_opll) take: the System 32 and Mitchell's board have no YM2151.
    ('gx400', 'konami', 'mitchell', 'sys16', 'sys18', 'sys24', 'sys32', 'xboard', 'yboard'): (
        'retrorecomp.ym_opm',
    ),
    # The Sega 315-5296: the System 18's, the System 32's and the Y Board's.
    ('sys18', 'sys24', 'sys32', 'yboard'): (
        'native/sega_arcade/sega_io_5296.c',
        'native/sega_arcade/sega_io_5296.h',
    ),
    ('sys18', 'sys32'): (
        'native/rf5c68/rf5c68.c',
        'native/rf5c68/rf5c68.h',
        'native/ym_opn/ym_opn.cpp',
        'native/ym_opn/ym_opn.h',
        'retrorecomp.ym_opn',
    ),
    # The maths chips of the 171-5797 ROM board, of the X Board and of the Y Board.
    ('sys16', 'xboard', 'yboard'): (
        'native/sega_arcade/sega_math.c',
        'native/sega_arcade/sega_math.h',
    ),
    # The tilemaps, the sprites and the palette of the 16-bit boards: the System 16 and 18's; the X Board reads its layers and its palette. With the merge of what a run saw.
    ('sys16', 'sys18', 'xboard', 'yboard'): (
        'native/sega_arcade/sega16_video.c',
        'native/sega_arcade/sega16_video.h',
    ),
    # Neutral: a board that calls one of them adds its id.
    ('gx400', 'konami', 'mitchell', 'sys16', 'sys18', 'sys24', 'xboard', 'yboard'): (
        'retrorecomp.board_places',
    ),
    # The Sega X Board (in development, docs/SEGA_XBOARD.md): its catalogue, its romset reader and the chips no other
    # machine has yet (a machine that takes one adds its id). Its 68000 instances come from the shared group
    # 'm68000_boards' (the profile's `stamp_groups`).
    ('xboard', 'yboard'): (
        'native/segapcm/segapcm.c',
        'native/segapcm/segapcm.h',
    ),
    # The scripted routes of the cabinets with a wheel, a stick or pedals.
    ('gx400', 'sys24', 'xboard', 'yboard'): (
        'retrorecomp.sega_cabinets',
    ),
    ('gx400', 'konami'): (
        'native/konami_machine/k007232.h',              # konami_walk.h walks its state
        'native/konami_machine/konami_walk.h',
    ),
    # The scripted play routes of a cabinet with a stick and buttons.
    ('gx400', 'konami', 'mitchell'): (
        'retrorecomp.konami_routes',
    ),
    ('gx400', 'konami/base'): (
        'native/konami_machine/k007232.c',
    ),
    # The machine of the PC Engine and of the PC Engine CD (docs/PC_ENGINE_CD.md): the bridge to the pinned engine, its snapshot, the
    # backup memory, our copies of nine engine files and the build module. One machine, two kinds of media: no second copy.
    ('pce', 'pcecd'): (
        'retrorecomp.pce_knowledge',
        'retrorecomp.systems.pc_engine',
        'native/pce_main.c',
        'retrorecomp.pce_conversion',
        'retrorecomp.pce_rom',
        'native/hostkit/adapters/rrhk_pce.c',
        'native/pce_backup.c',
        'native/pce_backup.h',
        'native/pce_engine/adpcm.cpp',
        'native/pce_engine/block.cpp',
        'native/pce_engine/cdda.cpp',
        'native/pce_engine/pcm.cpp',
        'native/pce_engine/raster.cpp',
        'native/pce_engine/runtime.cpp',
        'native/pce_engine/scanline.cpp',
        'native/pce_engine/scsi.cpp',
        'native/pce_engine/video.cpp',
        'native/pce_machine.cpp',
        'native/pce_machine.h',
        'native/pce_machine_internal.hpp',
        'native/pce_snapshot.cpp',
        'native/pce_snapshot.h',
        'retrorecomp.pce_build',
    ),
    # What the Amiga CD32 shares with the other two: vAmiga as they adapt it, the pad's bits, the reading of a ROM file and the generator of native code.
    # RR-Chips, the second core of the Amiga 500 and the Amiga 1200 (machine_cores.py): its stamps only, never the primary core's.
    ('amiga/chips', 'a1200/chips'): (
        'retrorecomp.amiga_chips',
        'retrorecomp.amiga_chips_game',
        'native/amiga_chips/session/CMakeLists.txt',
        'native/amiga_chips/session/RrBlitterShape.h',
        'native/amiga_chips/session/floppy.cpp',
        'native/amiga_chips/session/floppy.h',
        'native/amiga_chips/session/session.cpp',
        'native/amiga_chips/session/session.h',
    ),
    # The second core of the Amiga CD32 and of the CDTV (machine_cores.py): RR-Chips in the place of vAmiga's chips.
    ('cd32/chips', 'cdtv/chips'): (
        'native/amiga_cd32/cd32_chips.cpp',
        'retrorecomp.amiga_cd32_chips',
    ),
    # The chips themselves, which those two are made of too, with the processor's side of them.
    ('amiga/chips', 'a1200/chips', 'cd32/chips', 'cdtv/chips'): (
        'licenses/rr-chips.md',
        'native/amiga_chips/CMakeLists.txt',
        'native/amiga_chips/check/cpu68000/SubComponent.h',
        'native/amiga_chips/check/cpu68000/utl/hints.h',
        'native/amiga_chips/check/cpu68000/utl/support/Bits.h',
        'native/amiga_chips/check/cpu68000/vaconfig.h',
        'native/amiga_chips/include/rr_amiga_chipset.h',
        'native/amiga_chips/session/game_cpu.cpp',
        'native/amiga_chips/session/game_cpu.h',
        'native/amiga_chips/src/agnus.cpp',
        'native/amiga_chips/src/agnus.h',
        'native/amiga_chips/src/amiga.cpp',
        'native/amiga_chips/src/amiga.h',
        'native/amiga_chips/src/blitter.cpp',
        'native/amiga_chips/src/blitter.h',
        'native/amiga_chips/src/bus.h',
        'native/amiga_chips/src/capi.cpp',
        'native/amiga_chips/src/chip_ram.h',
        'native/amiga_chips/src/cia.cpp',
        'native/amiga_chips/src/cia.h',
        'native/amiga_chips/src/copper.cpp',
        'native/amiga_chips/src/copper.h',
        'native/amiga_chips/src/denise.cpp',
        'native/amiga_chips/src/denise.h',
        'native/amiga_chips/src/disk.cpp',
        'native/amiga_chips/src/disk.h',
        'native/amiga_chips/src/fits.cpp',
        'native/amiga_chips/src/keyboard.cpp',
        'native/amiga_chips/src/keyboard.h',
        'native/amiga_chips/src/lisa.cpp',
        'native/amiga_chips/src/lisa.h',
        'native/amiga_chips/src/mfm.cpp',
        'native/amiga_chips/src/paula.cpp',
        'native/amiga_chips/src/paula.h',
        'native/amiga_chips/src/ports.h',
        'native/amiga_chips/src/sound.cpp',
        'native/amiga_chips/src/sound.h',
    ),
    ('amiga', 'a1200', 'cd32', 'cdtv'): (
        'native/amiga_machine/amiga_session.h',
        'retrorecomp.amiga_codegen',
        'retrorecomp.amiga_kickstart',
        'retrorecomp.amiga_translate',
        'retrorecomp.amiga_vamiga',
        'retrorecomp.amiga_vamiga_display',
        'retrorecomp.amiga_vamiga_ports',
        'retrorecomp.amiga_vamiga_session',
        'retrorecomp.m68020_lengths',
    ),
    # What Commodore's two CD machines share: their discs, their ROMs, the machine around the board of each.
    ('cd32', 'cdtv'): (
        'native/amiga_cd32/CMakeLists.txt',
        'native/amiga_cd32/cd32_code.cpp',
        'native/amiga_cd32/cd32_code.h',
        'native/amiga_cd32/cd32_disc.cpp',
        'native/amiga_cd32/cd32_beat.h',
        'native/amiga_cd32/cd32_disc.h',
        'native/amiga_cd32/cd32_frame.h',
        'native/amiga_cd32/cd32_game.cpp',
        'native/amiga_cd32/cd32_host.h',
        'native/amiga_cd32/cd32_machine.cpp',
        'native/amiga_cd32/cd32_machine.h',
        'native/amiga_cd32/cd32_reference.cpp',
        'native/amiga_cd32/cd32_sound.cpp',
        'native/amiga_cd32/cd32_sound.h',
        'native/amiga_cd32/cd32_view.h',
        'native/amiga_cd32/cd_board.h',
        'native/hostkit/adapters/rrhk_amiga_cd.inc',
        'native/hostkit/adapters/rrhk_amiga_keys.h',
        'retrorecomp.amiga_cd32',
        'retrorecomp.amiga_cd32_build',
        'retrorecomp.amiga_cd32_conversion',
        'retrorecomp.amiga_cd32_disc',
        'retrorecomp.amiga_cd32_rom',
        'retrorecomp.amiga_cd32_vamiga',
    ),
    # The CUE and ISO reader of the PlayStation, which the PC Engine CD, the CD images of adventure games and the CD-i use too.
    ('psx', 'pcecd', 'scummvm', 'cdi', 'megacd', 'saturn', 'cd32', 'cdtv'): (
        'retrorecomp.pcecd_build',
        'retrorecomp.cd_chd',
        'retrorecomp.chd_native',
        'retrorecomp.psx_disc',
    ),
    # A disc kept zipped (a CUE sheet and its BIN files in one ZIP): the one reader that unpacks it for every machine that takes
    # discs (retrorecomp/disc_zip.py). It decides which bytes a disc conversion reads. Game role.
    ('psx', 'pcecd', 'cdi', 'megacd', 'saturn'): (
        'retrorecomp.disc_zip',
    ),
    # The damaged copies of a quick state (« RR16ST1 ») a conversion shows its game. Game role.
    ('psx', 'cd32', 'cdtv'): (
        'retrorecomp.console16_states',
    ),
    ('psx', 'pcecd'): (
        # the pure-Python CHD reader and its numbering of sectors (moved from pcecd_chd for the PlayStation's CHD discs)
    ),
    # The start chosen among variants played on the reference (route_start, lifted from pce_conversion on 12 November 2026):
    # the PC Engine and the MSX family call it.
    ('pce', 'pcecd', 'msx', 'msx2', 'msx2plus'): (
    ),
    # The text of the three state rules of the MC68000 steps (LINK A7, UNLK A7, NEGX) is the Mega Drive's own: it is an input of the four
    # machines that apply it. It is listed with owners by id because the Mega Drive cannot join a shared group without editing its
    # profile, which would move its stamp; the three others take the module that applies it through `shares:m68000_state_rules`.
    ('cps1', 'md', 'ng', 'x68'): (
    ),
    # The Light Phaser catalogue of the Master System (`light_phaser_game`, `game_tags`); the 16-bit guns (`guns16`) reuse its
    # title normaliser. Game role.
    ('sms', 'gg', 'md', 'snes', 's32x', 'megacd'): (
        'retrorecomp.peripherals',
    ),
    # The guard of a runtime built with a recorded profile (gameboy_pgo.py, sega8_pgo.py): a machine that takes a profile joins
    # this group, which moves its own stamp only.
    ('gb', 'gbc', 'sms', 'gg'): (
        'retrorecomp.pgo_guard',
    ),
    ('sms', 'gg'): (
        # The Master System and Game Gear build (native/CMakeLists.txt, which refuses any other GAME_SYSTEM) and what only it
        # compiles or reads: the launcher, the learning store, the Light Phaser, the paths, the glue and state pieces
        # sega8_conversion pastes into the runner, and the check targets of that CMake file. Game role.
        'native/CMakeLists.txt',
        'native/banked_cpu_checks.c',
        'native/banked_dispatch.c',
        'native/frame_stop_checks.c',
        'native/gamestate.inc',
        'native/gamestate_checks.c',
        'native/host_checks.c',
        'native/host_control.h',
        'native/input_checks.c',
        'native/launcher.c',
        'native/lazy_data_checks.c',
        'native/learning.c',
        'native/learning.h',
        'native/learning_posix.c',
        'native/lightphaser.c',
        'native/lightphaser.h',
        'native/lightphaser_checks.c',
        'native/manifest.inc',
        'native/paths.c',
        'native/paths.h',
        'native/paths_posix.inc',
        'native/presentation_checks.c',
        'native/psg_runs.inc',
        'native/psg_state.inc',
        # The recorded profile of the runtime and its record (retrorecomp/sega8_pgo.py).
        'native/sms_runtime.json',
        'native/sms_runtime.profdata',
        'native/sms_sprite_probe.c',
        'native/video_frame.h',
        'native/video_probe.c',
        'native/video_checks.c',
        'native/sms_cart_ram.inc',
        'native/video_mode4.inc',
        'profiles/example.sms.toml',
        # The gameplay records and learned seeds of each core (machine_cores.py): what a conversion of theirs reads.
        'retrorecomp.core_records',
        'retrorecomp.sega_dumps',
        'retrorecomp.sega_evidence',
        # Their converter (moved out of core, which keeps what every machine shares).
        'retrorecomp.sega8_conversion',
        'retrorecomp.sega8_pgo',
        'retrorecomp.systems.game_gear',
        'retrorecomp.systems.master_system',
        'retrorecomp.validation',
    ),
    # The shell every converter shares (conversion_common) is under ALL above, with the host kit's shell (every console
    # links it; console16_video.h is included by the kit's video shell). Game role.
    # The interface of the 16-bit host, which includes the guns' header: the machines that compile it, with a gun or not. Game role.
    ('md', 'snes', 's32x', 'megacd', 'ng', 'cps1', 'cps2', 'shares:arcade_player'): (
        'native/gun16.h',
        'native/retro_console16.h',
    ),
    # The light guns of the 16-bit consoles: the model (the Mega-CD compiles the Mega Drive's as it is), the table of games and the hooks in the
    # private engine copies. Game role.
    'shares:guns16': (
        'native/gun16.c',
        'native/gun16_checks.c',
        'retrorecomp.gun16_runtime',
        'retrorecomp.guns16',
    ),
    'shares:md_prefetch': (
        'native/md_prefetch.h',      # md_prefetch.inc includes it
        'native/md_prefetch.inc',
    ),
    # Dense lookup tables in generated C (table slimming, 1.15.0): the narrowest type, pages where they pay. Owned by every machine
    # whose generator writes its maps with it: CPS-1/2 (cps1_codegen), the Neo Geo code generator's group, the arcade 68000 boards,
    # the Game Boy and Color (gameboy_build) and the Mega Drive Z80 generator's group. Game role.
    ('cps1', 'cps2', 'gb', 'gbc', 'shares:neogeo_codegen', 'shares:m68000_boards', 'shares:megadrive_z80'): (
        'retrorecomp.dense_tables',
    ),
    'shares:megadrive_z80': (
        'retrorecomp.megadrive_z80_timing',
        'retrorecomp.megadrive_z80',
    ),
    'shares:neogeo_native': (
        'native/neogeo_reference.h',      # neogeo_native.c includes it
        'native/neogeo_native.c',
        'native/neogeo_native.h',
    ),
    # The sound Z80 of the arcade boards that joined after 1.12.1 (docs/CPU_Z80.md): generator and instances. Game role.
    'shares:z80_boards': (
        'native/z80_board_cpu.c',
        'native/z80_board_cpu.h',
        'retrorecomp.z80_boards',
    ),
    'shares:neogeo_build': (
        'retrorecomp.neogeo_z80',
        'retrorecomp.zip_sets',
    ),
    # The corrections of Geolith's Musashi 68000 (m68kops.c) that the Neo Geo, the CPS-1 and the X68000 build from; the Mega Drive
    # does not use this copy. Game role.
    'shares:musashi_fixes': (
        'retrorecomp.musashi_fixes',
    ),
    # The gates and the evidence about the delivered file (liveness, packed replay) that the converters share;
    # delivery_evidence calls the gates, so a machine that uses it joins this group.
    'shares:conversion_gates': (
        'retrorecomp.conversion_gates',
        'retrorecomp.delivery_evidence',
    ),
    # The module that applies the Mega Drive's state rules to the translated steps of the Neo Geo, the CPS-1 and the X68000 (the text it
    # reads, `megadrive_rules`, is listed under the four machines). Game role.
    'shares:m68000_state_rules': (
        'retrorecomp.m68000_state_rules',
    ),
    # One or several 68000 of an arcade board on the Musashi chain (retrorecomp/m68000_boards.py): the machines added from December
    # 2026. The machines before them keep their own files. Game role.
    # The arcade player of the machines that joined after 1.12.1 (docs/ARCADE_PLAYER.md): the program around the board, its tables and its conversion loop.
    'shares:arcade_player': (
        'native/arcade_player/arcade_board.h',
        'native/arcade_player/arcade_core.c',
        'native/arcade_player/arcade_core.h',
        'native/arcade_player/arcade_dip_page.c',
        'native/arcade_player/arcade_dip_page.h',
        'native/arcade_player/arcade_hints.c',
        'native/arcade_player/arcade_hints.h',
        'native/arcade_player/arcade_main.c',
        'native/arcade_player/arcade_saves.c',
        'native/arcade_player/arcade_saves.h',
        'native/arcade_player/arcade_window.h',
        'retrorecomp.arcade_conversion',
        'retrorecomp.arcade_game',
        'retrorecomp.arcade_hints',
        'retrorecomp.arcade_machine',
        'retrorecomp.arcade_regions',
    ),
    'shares:m68000_boards': (
        'native/m68000_board_conf.h',
        'native/m68000_board_cpu.c',
        'native/m68000_board_cpu.h',
        'native/m68000_board_instance.h',
        'native/m68000_board_names.h',
        'native/m68000_board_observe.c',
        'native/m68000_board_observe.h',
        'native/m68000_board_sched.c',
        'native/m68000_board_sched.h',
        'retrorecomp.m68000_boards',
    ),
    'shares:neogeo_codegen': (
        'retrorecomp.neogeo_codegen',
    ),
    # What the host kit's adapters of the disk computers share (the guest keyboard, the captured mouse, the floppy drives...), included by each adapter. Host role.
    'shares:hostkit_computer': (
        'native/hostkit/adapters/rrhk_computer.inc',
    ),
    # A save that another program holds, for the machines that keep what a game wrote on its disks: told apart from « no save » and never
    # written over (native/save_read.h), and the notice that says so (host role, in HOST_NATIVE above).
    # One reading of a save file, and one end of a match, for them, for cart_save.c, for the PlayStation's memory card and for the saves of the
    # Neo Geo and the CPS boards (their own files); it names the helper that sets an unusable file aside.
    ('shares:held_saves', 'psx', 'saturn', 'ng', 'cps1', 'cps2', *CART_SAVES): (
        'native/save_read.h',
        'native/save_set_aside.h',
    ),
    # That helper: the PlayStation's memory card, the one-file saves of the Atari ST, the Commodore 64 and the Nintendo 64, the cartridge saves of the
    # Game Boy, the Game Boy Color, the Game Boy Advance and the NES, the saves of the Neo Geo and the CPS boards, the copies of written disks, the
    # X68000's SRAM. cart_save.c moves to it in a later release, with identical results, and its machines join the owners then.
    ('atarist', 'c64', 'cps1', 'cps2', 'gb', 'gbc', 'gba', 'n64', 'nes', 'ng', 'psx', 'x68', 'shares:disk_copies'): (
        'native/save_set_aside.c',
    ),
    # A cartridge save that a game made before 1.20.0 left in a misspelled folder (Windows, a path with an accent), found again.
    ('gb', 'gbc', 'gba', 'nes'): (
        'native/save_misspelled.h',
    ),
    'shares:held_saves': (
        'native/hostkit/adapters/rrhk_save_held.inc',
    ),
    # Whether a disk computer's program loads behind a picture that stands still, so that the host may run its frames unpaced (header only).
    ('amiga', 'a1200', 'atarist', 'c64'): (
        'native/disk_loading.h',
        'native/wide_digest.h',      # the digest of a picture, a RAM or a state that the runs of one build compare (header only)
        # The one hint of a game's start (the disk keys, the first page's keys), of the adapters that say one. Host role.
        'native/hostkit/adapters/rrhk_start_hint.inc',
    ),
    # The on-screen keypad of a gamepad player (docs/HOST_KIT.md 2.6): an adapter includes it and calls it from hooks the shell already
    # calls; hashed by the machines whose adapter includes it only (the ColecoVision). Host role (in HOST_NATIVE above).
    'shares:hostkit_keypad': (
        'native/hostkit/adapters/rrhk_keypad.inc',
    ),
    # The player's « sprite flicker reduction » (F5: its key, menu row, help line and preference), one text for the adapters whose video
    # chip drops sprites past a per-line limit (Master System, Game Gear, SG-1000, ColecoVision; the MSX family on its F2 row only, F5
    # being its fast loading). Host role (in HOST_NATIVE above).
    'shares:hostkit_sprite_option': (
        'native/hostkit/adapters/rrhk_sprite_option.inc',
    ),
    # The discs a game holds, one format for the machines that join it (retrorecomp/disc_pack.py): the profile lists the group. Its
    # Python side reads through `psx_disc`, so a machine that joins is in that module's owners too.
    'shares:disc_pack': (
        'native/disc_pack.c',
        'native/disc_pack.h',
        'native/disc_pack_sector.c',
        'native/disc_pack_sound.c',
        'native/disc_pack_encoder/disc_pack_encoder.c',
        'retrorecomp.disc_encoder',
        'retrorecomp.disc_pack',
    ),
    # The generator of guarded native code for the instructions a computer runs from RAM (the X68000 now, the Amiga when it joins). Game role.
    'shares:m68k_observed': (
        'retrorecomp.m68k_observed',
    ),
    # The shared paths of a 68000 computer: RAM code tied to the player's own media, firmware rows tied to a firmware image (the X68000; the
    # Amiga and the Atari ST when they share their paths). Game role.
    'shares:m68k_media_knowledge': (
        'retrorecomp.m68k_media_knowledge',
    ),
    # The schema 3 handling of path records that every machine of its kind shares (naming, comparing, uniting, salvaging and gathering
    # records, the player's library record): the 68000 computers' media knowledge stands on it. Game role.
    'shares:path_records': (
        'retrorecomp.path_records',
    ),
    # The banked Z80 chain of a machine whose main CPU is a Z80 (the Master System, the Game Gear, the MSX and the MSX2): what a machine declares
    # (its regions, its RAM cut, its M1 wait states) and the corrections of the Z80 state and of the reference CPU. Game role.
    # The emitter and the step loop it parametrises (native/banked_emitter.inc, banked_runtime.inc) are under shares:z80_main above;
    # native/banked_reference_state.inc is in shares:z80_chain_glue below. Formerly: which no
    # machine of the converter uses yet, is declared out of the stamps (NOT_INPUTS).
    # The TMS9918A video chip (native/tms9918): the state, the CPU's ports, the picture and the line the frame flag rises on, shared by
    # the machines that have it (the MSX family now, the SG-1000 and the ColecoVision next). Game role.
    # The SN76489A (native/sn76489): the TI sound chip of the SG-1000 and the ColecoVision, our own MIT module. Game role.
    # The box filter of the sound chips (native/audio_box.h): header only, machine-neutral. Game role.
    # The Z80 chain's CPU state record (native/z80_chain_state.inc) and the quick-state file helper (native/state_file.h). Game role.
    'shares:z80_chain_state': (
        'native/z80_chain_state.inc',
    ),
    'shares:state_file': (
        'native/state_file.h',
    ),
    # The copies of the disks a game writes, kept beside the game (native/disk_copies.inc): the Amstrad CPC and the MSX2+. Game role.
    'shares:disk_copies': (
        'native/disk_copies.inc',
    ),
    'shares:audio_box': (
        'native/audio_box.h',
    ),
    'shares:sn76489': (
        'native/sn76489/sn76489.c',
        'native/sn76489/sn76489.h',
    ),
    'shares:tms9918': (
        'native/tms9918/tms9918.c',
        'native/tms9918/tms9918.h',
        'native/tms9918/tms_tiles.inc',
    ),
    # The AY-3-8910 sound chip (native/ay38910): its counters, noise register and envelope and the three channel levels, shared by the
    # machines that have it (the MSX family now, the ZX Spectrum 128K and the Amstrad CPC next); each machine mixes and resamples it.
    # Game role.
    'shares:ay38910': (
        'native/ay38910/ay38910.c',
        'native/ay38910/ay38910.h',
    ),
    # The glue and the build steps every machine on the banked Z80 chain shares (native/z80_chain_glue.inc: the names of the bodies, the fallback's
    # accounting, the learning; retrorecomp/z80_chain_build.py: the generator, the bodies, the reference copy). Game role.
    'shares:z80_chain_glue': (
        # The copies between the translated registers and the reference CPU (z80_chain.banked_runtime pastes it ahead of the step
        # loop when Z80Machine.reference_state asks: the MSX family, the SG-1000, the ColecoVision, the ZX Spectrum and the CPC);
        # the Master System and the Game Gear keep the pair of their pinned runner.
        'native/banked_reference_state.inc',
        'native/z80_chain_glue.inc',    # includes native/z80_learned_set.h (shares:z80_main, with learning.c)
        'retrorecomp.z80_chain_build',
        # The CMake that names the files a game's resources embed (its own group once machines off the chain use it too).
        'retrorecomp.resource_rebuild',
    ),
    'shares:z80_main': (
        # The host's resampling and callback ring the chain's adapters include (rrhk_sms.c, rrhk_coleco.inc, rrhk_cpc.inc,
        # rrhk_msx.inc, rrhk_sg1000.inc, rrhk_zxs.inc), with the stereo filter it includes. Host role (HOST_NATIVE).
        'native/audio_output.inc',
        # The banked Z80 chain's emitter and step loop (z80_chain.banked_emitter, banked_runtime), the learned-window set
        # learning.c and the chain's glue include, and the stereo filter the chain's adapters include through audio_output.inc.
        # Game role.
        'native/banked_emitter.inc',
        'native/banked_runtime.inc',
        'native/dense_table_emit.h',   # the dense-table rule the emitter writes its maps with (z80_chain.banked_emitter stages it first)
        'native/stereo_fir.h',
        'native/z80_learned_set.h',
        'retrorecomp.cpu',
        'retrorecomp.z80_chain',
        # The Z80's bus cycles per encoding (the ULA contention's data, checked by tools/z80_timing_vectors.py).
        'retrorecomp.z80_timing',
        # Its evaluator: the delay a machine's contention rule adds, rendered into the bodies and the reference (z80_timed.py).
        'retrorecomp.z80_timed',
    ),
    # The Mega Drive's rules text the shared state-rule module reads (m68000_state_rules), for the Mega Drive and every
    # machine whose steps apply it. Game role.
    ('shares:m68000_state_rules', 'md', 's32x'): (
        'retrorecomp.megadrive_rules',
    ),
    # The 68000's instruction semantics and the decoder's exception table: the 68000 family and the Amiga 1200, whose
    # 68EC020 path generates through m68k_observed. Game role.
    ('family:m68000', 'a1200', 'cd32'): (
        'retrorecomp.m68000',
        'native/md_exception_decode.h',
    ),
    # The beam's counters, taken as they are by the Mega-CD. Game role.
    ('md', 's32x', 'megacd'): (
        'native/md_timing.h',
    ),
    # The small helpers of every generator of adapted engine text (replace, mask_source, write_changed). They name no machine: the module of
    # one machine is an input of its machines only (1.20.0). Game role.
    ('family:m68000', 'a1200', 'snes', 'sys32', 'mitchell', 'cd32'): (
        'retrorecomp.pinned_text',
    ),
    # The pinned checkouts of the 16-bit consoles and their setup (REPOSITORIES, dependencies16): the two consoles, the 32X, and every machine
    # whose generator reads the Mega Drive engine's 68000 decoder. Game role.
    ('md', 'snes', 's32x', 'shares:neogeo_codegen'): (
        'retrorecomp.engine_checkouts',
    ),
    # The qualified 68000 decoder tool and its driver (m68000_decoder_tool.decoder_tool): every machine whose build runs it, through the Mega
    # Drive's generator, neogeo_codegen or m68k_observed. Game role.
    ('md', 's32x', 'shares:neogeo_codegen', 'shares:m68k_observed'): (
        'native/md_decode_dump.c',
        'retrorecomp.m68000_decoder_tool',
    ),
    # The Neo Geo's decoder driver, built by neogeo_codegen.decoder_tool for every machine that runs it. Game role.
    ('shares:neogeo_codegen', 'shares:m68k_observed'): (
        'native/neogeo_decode.c',
    ),
    # The Neo Geo build: the machines that build with it, and the X68000, which takes its Geolith pin (GEOLITH_REV,
    # pinned_dependency). Game role.
    ('shares:neogeo_build', 'x68'): (
        'retrorecomp.neogeo_build',
    ),
    # The start of a route on a computer or console with a boot sequence (route_start) and the computers' long-route events. Game role.
    ('msx', 'msx2', 'msx2plus', 'pce', 'pcecd', 'coleco', 'sg1000', 'zxs'): (
        'retrorecomp.route_start',
    ),
    # The long-route events the computers and the Z80 chain's machines share. Game role.
    ('amiga', 'a1200', 'msx', 'msx2', 'msx2plus', 'coleco', 'sg1000', 'zxs'): (
        'retrorecomp.computer_routes',
    ),
    # The quick-state envelope seen from the converter (the damaged copies a game must refuse). Game role.
    ('cpc', 'zxs', 'msx', 'msx2', 'msx2plus', 'sg1000', 'coleco'): (
        'retrorecomp.state_envelope',
    ),
    # The walk of observed RAM code (the Amiga 500 and 1200, the Amiga CD32, the CDTV, the Atari ST), game role; player 1's gamepad as the joystick or the mouse
    # (« Acts as »), included by their adapters, host role (in HOST_NATIVE above). The second is here and not a stamp group: a group
    # is named by the machines' profiles, and a profile is a game input.
    ('amiga', 'a1200', 'atarist', 'cd32', 'cdtv'): (
        'native/hostkit/adapters/rrhk_pad_mouse.inc',
        'retrorecomp.m68k_record_walk',
    ),
    'family:rr16': (
        'native/console16_state.c',
        'native/console16_state.h',
    ),
    # Its staging module: the machines on the kit get a copy of it in their project (the X68000 compiles it from the tree).
    # The Master System and the Game Gear get it beside the common runtime (prepare_native_source); the Game Boy gets it
    # in the runtime folder of its project (gameboy_host).
    'family:host_kit': (
        'retrorecomp.hostkit',
    ),
    'family:m68000': (
        'native/m68000_backend.c',
        'native/m68000_backend.h',
        'native/m68000_backend_checks.c',
        'native/m68000_decode_rules_checks.c',
        'native/m68000_state_helpers.h',
    ),
}

INPUTS = _resolve(machine_inputs.manifest(SHARED_INPUTS))
