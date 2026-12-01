"""The inputs of the stamps, as data (docs/STANDARDS.md rules 4 and 5).

This module holds tables and no logic (but for the derivation of one CPU family's
owners from the profiles). `compilation_inputs` reads it to compute
the stamps (game, host and build) of each console's exported games.

* `INPUTS` is the explicit, reviewed manifest: every converter module and every
  file that may enter a stamp, grouped by the consoles that own it. Nothing is
  discovered on disk. It is the only place an owner is stated (there is no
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

from .systems import ALL_PROFILES

# Owner of an input that every console uses (including a console added later).
ALL = '*'

# The consoles that own the files of one CPU family: those whose profile declares the CPU. A machine with that CPU
# joins the family by being registered (systems/registry.py), not by an edit here.
M68000_FAMILY = tuple(profile.id for profile in ALL_PROFILES if any(cpu.arch == 'm68000' for cpu in profile.cpus))
# The machines on the 16-bit host family (quick-state ABI 'rr16') and those on the host kit (they name an adapter).
RR16_FAMILY = tuple(profile.id for profile in ALL_PROFILES if profile.quick_state_family == 'rr16')
HOST_KIT_FAMILY = tuple(profile.id for profile in ALL_PROFILES if profile.host_adapter)


def sharing(group: str) -> tuple:
    """The machines whose profile reuses one shared group of files (`SystemProfile.stamp_groups`)."""
    return tuple(profile.id for profile in ALL_PROFILES if group in profile.stamp_groups)


INTERFACE_MODULES = frozenset(('__init__', 'gui', 'i18n', 'ui_fonts', 'tooltips',
                               # How many compiler jobs and side-by-side processes a conversion may use right now: it
                               # changes how long a conversion takes, never what it builds or checks.
                               'core_budget',
                               # The window, split by responsibility (gui.py assembles the Application).
                               'gui_common', 'gui_drawing', 'gui_window', 'gui_queue', 'gui_conversion',
                               'gui_collection', 'gui_updates', 'gui_options', 'gui_sharing', 'gui_reports',
                               'gui_account', 'gui_leaderboard', 'console_menu',
                               # The closing card (a route from this PC to the shared base, two cards for the two ways of
                               # sending; Pillow pictures from rounded_ui; Arthur's pick of 19 Nov 2026).
                               'closing_card_view',
                               # Find firmware in a folder (Options): reads the player's files, writes only the Options fields.
                               'gui_firmware', 'firmware_search',
                               # Box art not found (Options): asks the player for a cover, applied by Reconvert.
                               'gui_covers',
                               # Front-end: the compiled games as a wall of box art (another view of Compiled Games).
                               'gui_front_end', 'front_end', 'front_end_view', 'front_end_menu',
                               # The toolbar's and the queue's own pictures (polylines registered in ICON_PATHS).
                               'gui_icons',
                               # Multiplayer: host or join a room, local or Internet (the lobby of retrorecomp/netplay); its
                               # rounded cards and round button (rounded_ui, Pillow pictures, proposal A of 19 Nov 2026).
                               'gui_multiplayer', 'multiplayer_view', 'rounded_ui',
                               # What a game the converter starts says (datas/logs/games, cut to 64 KB, 20 kept): no game reads it.
                               'game_logs',
                               # The command line for people and agents (docs/COMMAND_LINE.md): the commands, their exit codes and
                               # JSON, the diagnostic bundle, and the sync the window's Knowledge menu shares with it.
                               'cli_support', 'cli_commands', 'cli_doctor', 'base_sync',
                               # Custom settings per game (HOST_KIT.md D36): the profile file and the launch variable, converter side.
                               'game_profiles',
                               # The converter's rounded look (8 px): one skin for every ttk button, field, check box, frame and
                               # scroll thumb, built with Pillow; rounded_ui's pill buttons ask it (Arthur's pick of 19 Nov 2026).
                               'rounded_skin',
                               # Conversion time estimates in the window (assets/conversion-times.json); a conversion never reads them.
                               'gui_estimates', 'time_estimates',
                               # The log panel's welcome and the developer's message to the players, read from the site at start.
                               'gui_welcome', 'announcement',
                               # The window's colour themes (Options › Colour theme): a palette overlaid on branding.COLORS, which stays untouched.
                               'themes',
                               'dropfiles', 'updater', 'linux_desktop', 'queue_state', 'tk_threads', 'tk_later',
                               # The conversion line that takes new games while it runs (the window's runs and
                               # reconversions); it calls convert_in_groups and changes nothing a game is or does.
                               'live_queue',
                               # « Convert at low priority »: the window lowers its process while the line runs.
                               'run_priority',
                               # A cover applied to an export's executable and its start check (never a reconversion).
                               'cover_apply', 'cover_start',
                               'credits_demo', 'credits_music', 'dialogs',
                               'compiled_games', 'compiled_games_view', 'memory_view',
                               # « Delete game… » of Compiled Games (the exe, its report, the saves when asked).
                               'game_removal',
                               # The newest version an export is compatible with (the library only; reads the stamps).
                               'compatibility',
                               'report_schema',
                               # Do two exports compute the same frames (multiplayer): hashes generated sources after a
                               # conversion, for its report; it changes nothing a game is or does, and its own schema
                               # number is part of what it hashes.
                               'simulation_identity',
                               # The multiplayer recipe: makes and checks a ROM-free document and starts a conversion in
                               # recipe mode (the mode itself is in knowledge, feedback, core and batch, which are hashed).
                               'netplay_recipe',
                               # The netplay worker on the delay tier (the package retrorecomp/netplay): it starts
                               # finished games in a session and drives them through their pipes; no conversion
                               # reads it and it changes nothing a game is or does.
                               'netplay', 'session_pipe', 'session_game', 'input_records', 'session_transport',
                               'link_simulator', 'lockstep', 'time_sync', 'worker_channel', 'worker', 'worker_client',
                               'scripted_inputs', 'launch',
                               # How a light-gun game is played in a match (the lobby's modes and the reviewed table by dump).
                               'gun_modes',
                               # The rollback tier of the driver (a subclass of `lockstep`): it only commands a game through the same pipe.
                               'rollback',
                               # Stage 2, the local-network room (lan_transport is the only module of the package that imports
                               # socket): the invitation, the keys and handshake, the control and datagram codecs, the limits,
                               # the host's log, the room's worker and the command line of the two-PC test.
                               'invitation', 'internet_key', 'reach', 'firewall_check', 'handshake', 'sealing', 'control', 'datagram', 'limits', 'room_log', 'lan_transport',
                               'room_worker', 'room_cli', 'lag_link',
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
                               'game_details','game_metadata','game_card_view','rom_sources',
                               # Sharing discoveries never runs during a conversion.
                               'knowledge_build','knowledge_exchange','online','shared_batch',
                               # Finds the system CA bundle for the frozen Linux converter's own HTTPS requests; no game reads it.
                               'tls_roots',
                               # Removes build folders once a game is published;
                               # it never changes what a game is or does.
                               'build_cleanup',
                               # The registration list of the machines: a new machine adds one line there and
                               # no other console's stamp moves (docs/NEW_MACHINE.md).
                               'registry',
                               # The definition of the stamps: see the docstring above.
                               'compilation_inputs', 'stamp_inputs'))

# Modules that judge, never build (docs/UPGRADES.md, "Roles"): they decide whether an export is current, schedule and
# organise conversions, say where files live, choose how long discovery runs, or record what happened, and put nothing into
# a game's generated code, build, embedded resources or runtime. No stamp hashes them, like the interface modules: a change
# to one moves no stamp. A module whose change could alter what a built game is or does is never listed here (fail closed);
# a module that did both was split first (batch's publication step is in `publishing`, a host module). Discovery-only logic
# (which routes are tried, for how long) changes what a NEW conversion may find, never a game already converted: such a
# change reaches existing exports at their next reconversion, not through a stamp.
JUDGE_MODULES = frozenset((
    # Compares a receipt with the running converter's request and stamps: decides between current, upgrade and full
    # conversion. It is the judge itself; what it compares (the stamps, the request's values) is hashed elsewhere.
    'freshness',
    # The queue: identifies each file, resolves its options, asks freshness, calls the machine's converter, writes the
    # report and the receipt. Every value it hands a converter is part of the request it hashes (passes, frames, scan level,
    # options, title, cover); which file is published and how is `publishing.stage_build` and `publish_build` (host).
    'batch',
    # The four scan levels and each machine's discovery budget (routes, passes, frames): how long discovery runs. The passes
    # and frames the batch resolves from them are request values.
    'scan_levels',
    # Reproducible pseudo-random controller routes for the long discovery scans (extended, thorough): which routes are
    # tried. Host inputs only; no guest memory or game code is patched.
    'random_routes',
    # Where the application, its data, preferences, caches and games live (never what a file holds): every input a
    # conversion reads through these paths is hashed by its content (listed files, ROM and firmware digests, knowledge).
    'paths',
    # The identity trailer appended to a published executable after it is built and packed: a copy of report fields for
    # the lobby and the collection, read by the converter, never by the game (like report_schema, an interface module).
    'export_identity',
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
# unlisted. Evidence and limits: docs/UPGRADES_HISTORY.md, "Exports of 1.6.3 in 1.6.4". The X68000 would have no entry in any
# case: its request carries an SDK stamp (`x68_sdk`) derived from the game stamp, which this mechanism does not recompute.
# The tree of 1.10.0 listed the game stamps of 1.9.1 for twenty consoles (docs/UPGRADES.md, "Exports of 1.9.1 in 1.10.0").
# The trees of 1.11.1 and 1.11.2 list the game stamps of 1.11.0 (tag v1.11.0) for twenty-two consoles, and drop those of
# 1.10.0 (1.11.2 moves no stamp, so the 1.11.1 stamps are the current ones and 1.11.0's stay listed one release longer).
# Their only changed game inputs are `cartridge16` (Mega Drive header cases: what another console reads is unchanged)
# and `megadrive_codegen` (its new step runs with the Mega Drive rules only), so a game converted by 1.11.0 does what it
# did (docs/UPGRADES.md, "Exports of 1.11.0 in 1.11.1"). None for the Mega Drive (header cases), the PlayStation and the
# PC Engine CD (1.11.0 exports did not start), the Game Boy Advance (interrupt returns), and never for the X68000
# (above). Each entry: the Windows converter of 1.11.0 (Python 3.14, equal to assets/release-stamps.json), then the
# Linux one (Python 3.13.5); both computed from `git archive v1.11.0`, the Linux fingerprints equal to those the
# published Linux converter of 1.11.0 gives with `_compilation-inputs`.
LEGACY_GAME_STAMPS: dict[str, tuple[str, ...]] = {
    'a1200': ('f95c1af7c720d95e2fd0ce9b0ddb50acaad4c8860557d630d0bfdea1c2e8fc55',
        'b5fbb19045863357668e6a32218367eca23afdc71e8de46fae1d53dd3f05d652'),
    'amiga': ('0b62fd22e05edc7df2822e26b4d5100eab2aac4732961deb7cb8c2c70ee8884a',
        '53e47d75efe18878c0d93ff9dad591151570332b14fab4aa3f1e5967fcc5c69e'),
    'atarist': ('12ee9abf7a49bc83972bedc704f93cb9fca87555df9d729bae4f47d04f025298',
        'b2b032f6f9e7c3822ef25f3b053b40090fd0c2dcf496066de5b6233d8ed3c39c'),
    'coleco': ('acb9e9e50942c0cb28bed3350c05fd04c6dc2fe4a8328d5ee290859f67ba452f',
        '17a806212e7256b28989461027a2d680d5c0af3de47190e75303cef579b59848'),
    'cpc': ('dd7f51952ee2a7514a1ebec46ce6c491b8aa22900d9f95fd4fd7c402929161d8',
        '52ca2b1b9305e2b194ad81a4bf5ab985c0c5596e5ad3ec1b373af0ca2d4087fc'),
    'cps1': ('d43e9fc56f67b930c82f86fa6a6153306380f87e2637b6a2677c74ef7436cf8c',
        '08b127719a98a96ff9324ae67b2d9f1f7184f13f4abc99678caf646447d3f2fc'),
    'cps2': ('30afe4892306f6d402e07cabea39f1f503cef83982171dfef330b6e0fc1f5896',
        '1788fab52025c6fec541c97055200268d1404936a77db0fa3a63b50caeff1b02'),
    'gb': ('6d27e5f88d20888f7eaeb1d42786c2a4ae8476cd198c2d465e73ff8bfa826bef',
        '97d1eb153eb482a16ec6035a0beae8075f224a001b8f13d346d90f01dd13a549'),
    'gbc': ('78b1547a70d25d05171aec09a97919cd9c6a39936e7bb765f754372a7df9e4e8',
        'eb22b1de59e48859b971e3ee1bdcb87590f71a93be83331a0d180cad7730e908'),
    'gg': ('64078cd67fbda92b0140b69912d3265e16db0203bd9ff83bd89eb3187d302075',
        '94025abb86b5199e2b8fcf79df8a80e1d384e33cef6b9d07911edbd85f3befbb'),
    'msx': ('97f473a8be240842e1f85e9b44ace04fe02c0b0f3e3d1d8c45ee1ea467a8ca1a',
        '8c9f7fcce312aab272855458a48082e071b93dcc7e5b177191f9878cf6a6c167'),
    'msx2': ('be93a98d7b09d4d9ec753e9f622582d9c9c1efd6c76a459062c2fb6ed60c8ce7',
        '7aa481939619ffe0dbd16c6f76bd2460f078ae58f5bb4a7a26ae518c71b842bf'),
    'msx2plus': ('c3bce62c492699d841467f1b85621e054a42751077cd1daafbbed58b4d7feb0d',
        '296049f87916b9ecd3ab1b3a2a82219c3503926a0ab1232cfe051691dda66b40'),
    'n64': ('67af918ebb990399ced0263985a1f9b15f24740b2032688bba0c3be1835da4e6',
        '0cb9f9721a24faae1008fa60f174a9c1bd53c8750940defdd0b553fe70dc0074'),
    'nes': ('db40458d2a9b9115c9e3994f5f9c6b6663dd6c418f4df357b83eba45a22e4e74',
        '83745c734a693dca474b9dddf32fb21da374cb389b69ba63c28d28812da1c677'),
    'ng': ('ea59cad0a467bcaf0802710eded76769e49c7a15b00af9c6f86c33ddd2cc30d4',
        '38257d9c62b7e9e4c95498f7f35c3e09603de7d5dd32db953eed92718803bcbb'),
    'pce': ('5fc2013031fb6c4278741901301b025ffe2b9d5af80ae621f9390b4e942e1aed',
        '6d1ab7691b76d3b95f74c795d3e73f1cb00cec72354c04832c377fed378f4ff6'),
    'scummvm': ('b8b7e19d6089a4b4331ddf46bcb4b478ede778bc50f084fe627ac38d6562f082',
        '3101173689bce0ddfd471fb7e15722e6381b2ac387f9f624ea55b5d7f9ebd872'),
    'sg1000': ('8c0b949b5eaadc57f4aea50dd6fb7acaa2a62b54f0b9fa0710356a1c24f6df25',
        'f510f2fa9c213409c481c74527d630bb8319730c543e84144c0496e3291ebd30'),
    'sms': ('9ef0520465cb6d91e26303facf29ce392a6c53c09517a0635758e2b0e87442ae',
        'cfd091fbc5d181701248924f3526319881171a7cf637c96afd1bfbd2c34970b0'),
    'snes': ('15bd0afefce4d2d9688e8d0ebb3bf0f2b2fc289c4ac2049c96ebf7f987f9d33e',
        'e1d0afddeebee52a287702af883dfaf343587cdcc94b5dff55fac729a51601b9'),
    'zxs': ('8be89a5229da57a17b852ce2cdcd2f092fc5c195a88253eba49901a60920c550',
        'ef46b48133896646b5bff8a129b4c126cb1608766523d77e0cb52bc201dffaa6'),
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
    'cover_titles', 'metadata', 'languages',
    # Placing the finished EXE beside the others.
    'publishing', 'windows',
    # Converter-only shells.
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
    'hostkit/hostkit.h', 'hostkit/hostkit_internal.h', 'hostkit/hostkit_session.h',
    'hostkit/shell/rrhk_audio.c', 'hostkit/shell/rrhk_events.c', 'hostkit/shell/rrhk_input.c',
    'hostkit/shell/rrhk_main.c', 'hostkit/shell/rrhk_menu.c', 'hostkit/shell/rrhk_options.c',
    'hostkit/shell/rrhk_pointer.c', 'hostkit/shell/rrhk_ring.c', 'hostkit/shell/rrhk_session.inc', 'hostkit/shell/rrhk_chat.inc',
    'hostkit/shell/rrhk_crt_shader.inc', 'hostkit/shell/rrhk_crts.inc', 'hostkit/shell/rrhk_mice.inc',
    'hostkit/shell/rrhk_resume.inc',
    'hostkit/shell/rrhk_timing.c',
    'hostkit/shell/rrhk_video.c',
    # (the adapters of the machines on the kit are added from their profiles below)
    'hostkit/adapters/rrhk_x68k.inc', 'hostkit/adapters/rrhk_computer.inc', 'hostkit/adapters/rrhk_amiga.inc',
    'hostkit/adapters/rrhk_atarist.inc', 'hostkit/adapters/rrhk_n64.inc', 'hostkit/adapters/rrhk_keypad.inc',
    'hostkit/adapters/rrhk_text.h', 'hostkit/adapters/rrhk_sprite_option.inc',
    # The Amstrad CPC's (in development, its adapter to come): the boot key sequence player and its key table.
    'hostkit/adapters/rrhk_boot_keys.h', 'hostkit/adapters/rrhk_cpc_keys.h')) | frozenset('hostkit/' + profile.host_adapter for profile in ALL_PROFILES
                                                    if profile.host_adapter)
# No file outside the prefixes below is a host input any more: THIRD_PARTY_NOTICES.md, the complete public list of the converter
# distribution, is embedded in no game since 1.7.3 (each game embeds the notices of its own components, notices.py).
HOST_FILES = frozenset()
HOST_PREFIXES = ('licenses/', 'assets/Retro-Recomp-icon-', 'assets/Retro-Recomp.ico',
                 'assets/tag-shooting.png')


# How a listed file is hashed. Text is hashed with its line ends normalised
# (CRLF becomes LF), so a Windows working tree, `git archive` and Linux agree;
# `.gitattributes` also pins LF for these types. Binary files are hashed as is.
# A listed file whose type is in neither set is an error: classify it here.
TEXT_SUFFIXES = frozenset(('.c', '.cmake', '.cpp', '.def', '.h', '.hpp', '.inc', '.json', '.md', '.py', '.rc', '.toml', '.txt'))
BINARY_SUFFIXES = frozenset(('.gz', '.ico', '.otf', '.png', '.xz'))
# Text files whose exact bytes are pinned by a checksum (-text in .gitattributes).
RAW_FILES = frozenset(('assets/neogeo-catalogue.json', 'assets/cps1-catalogue.json', 'assets/cps2-catalogue.json',
                       # The ScummVM patch is applied byte for byte (-text) and the GPL text is pinned LF (.gitattributes).
                       'native/scummvm/patches/0001-retrorecomp-pack-launch-nodialog.patch',
                       'native/scummvm/patches/0002-retrorecomp-options-page.patch', 'native/scummvm/patches/0003-retrorecomp-theme-colours.patch',
                       'native/scummvm/patches/0004-retrorecomp-crt-looks.patch', 'native/scummvm/patches/0005-retrorecomp-game-profiles.patch',
                       'native/scummvm/patches/0006-retrorecomp-screen-effect-row.patch', 'native/scummvm/LICENSE',
                       # Debian's libmad security patches, pinned by their SHA-256 in scummvm_build.LIBMAD_PATCHES.
                       'native/scummvm/libmad/md_size.diff', 'native/scummvm/libmad/length-check.patch'))

# Tracked files below native/, assets/, profiles/ and licenses/ that are deliberately not
# inputs of any stamp (exact paths, or prefixes ending in '/' or '-'): interface pictures
# and fonts, the converter-only leaderboard pictures, the locales and the credits, the
# knowledge snapshot and the cover and font tables, the UPX tools and their source archive.
# tests/test_stamp_inputs.py fails for a tracked file in those folders that is neither
# listed in INPUTS nor declared here.
NOT_INPUTS = (
    # The converter's CHD reader (retrorecomp/chd_native.py builds it with the converter's toolchain): it runs in the converter
    # only and no game compiles it. What it gives a game, a CHD's sectors, is checked hunk by hunk against the CRC of the CHD's map
    # and is already in the game key (the disc's digest) and in the packed game's bytes; listed as a game input it moved the
    # PlayStation's simulation identity (its engine files) without changing any game.
    'native/chd_sectors/chd_sectors.c',
    'assets/Retro-Recomp-banner.png', 'assets/Retro-Recomp-consoles.png',
    'assets/RetroRecomp-UI-JP.otf', 'assets/RetroRecomp-UI-SC.otf', 'assets/RetroRecomp-Mono.ttf', 'assets/board-',
    # Discord's white symbol on the toolbar's Discord button (gui_icons.discord_picture): read by the interface only.
    'assets/discord-symbol-white.png',
    'assets/compilation-knowledge.json.gz', 'assets/cover-references.json', 'assets/font-coverage.json',
    # The window's conversion time estimates (time_estimates.py): read by the interface only.
    'assets/conversion-times.json',
    # Each release's role stamps (compatibility.py, tools/release_stamps.py): read by the library only.
    'assets/release-stamps.json',
    'assets/credits/', 'assets/locales/', 'assets/tools/',
    # emu2413's own licence file, kept beside the vendored sources (its text is licenses/emu2413.md, which games embed).
    'native/msx_machine/emu2413/LICENSE',
    'licenses/upx-5.3.0-src.tar.xz',
    # Notices of the converter's own distribution (its Python runtime, its interface fonts, its Linux desktop parts) and of
    # development test vectors: no game embeds them, so they move no game's stamp. A notice a game embeds is declared on
    # its machine's profile instead (`notice_files`), and is then a host input of that machine only.
    'licenses/ShareTechMono.md', 'licenses/Linux-desktop.md', 'licenses/Noto.md', 'licenses/OpenSSL.md', 'licenses/Pillow.md', 'licenses/PyInstaller-hooks.md',
    'licenses/cryptography.md',
    'licenses/PyInstaller.md', 'licenses/Python.md', 'licenses/Tcl-Tk.md', 'licenses/zlib-ng.md', 'licenses/zlib.md',
    'licenses/SingleStepTests-z80.md', 'licenses/SingleStepTests-m68000.md',
    # The SM83 vectors are fetched for development tests and never shipped: their licence and their line in the upstream table move no stamp.
    'licenses/SingleStepTests-sm83.md', 'licenses/SingleStepTests-huc6280.md',
    # The m68k-recomp-core author's permission for the Atari ST (13 Nov 2026): a document of the repository, embedded in no game.
    'licenses/m68k-recomp-core-atari-st-permission.md',
    # Developer harnesses (tools/cps1_vector_selftest.py, tools/cps1_z80_vector_selftest.py, tools/neogeo_vector_selftest.py,
    # tools/neogeo_z80_vector_selftest.py, tools/cps1_kabuki_selftest.py, tools/cps1_eeprom_selftest.py, tools/cps1_qsound_selftest.py,
    # tools/cps1_persistence_selftest.py, tools/x68000_vector_selftest.py, tools/gameboy_sm83_vector_selftest.py, tools/pce_huc6280_vector_selftest.py, tools/pce_huc6280_native_vector_selftest.py): never built
    # into a game, so they move no stamp.
    'native/cps1_vector_checks.c', 'native/cps1_z80_vector_checks.c', 'native/neogeo_vector_checks.c',
    'native/neogeo_z80_vector_checks.c', 'native/cps1_kabuki_checks.c',
    'native/cps1_eeprom_checks.c', 'native/cps1_qsound_checks.c', 'native/cps1_persistence_checks.c',
    'native/x68000_vector_checks.c', 'native/gb_sm83_vector_checks.c', 'native/pce_huc6280_vector_checks.cpp',
    'native/pce_huc6280_native_checks.cpp', 'native/pce_snapshot_checks.cpp',
    'native/pcecd_disc_checks.cpp',                 # tools/pcecd_disc_selftest.py: the disc provider against two readers, never in a game
    'native/pcecd_mame_probe.cpp',                  # tools/pcecd_mame_compare.py: the drive against MAME, never in a game
    'native/msx_machine/msx_fdc_checks.c',          # tools/msx_fdc_selftest.py: the disk controller's checks, never in a game
    # The box filter of the sound chips (levels over guest cycles to samples): its header is the group `shares:audio_box` (the SG-1000 is the
    # first machine to build with it). tools/audio_box_selftest.py builds its checks, never in a game.
    'native/audio_box_checks.c',
    # tools/crt_look_selftest.py: the checks of the CRT and LCD looks (HOST_KIT D35; their code is in scanlines.h and scanline_sdl.h),
    # never in a game.
    'native/crt_look_checks.c',
    # The Z80 chain's CPU state and the quick-state file around the shared envelope: their headers are the groups `shares:z80_chain_state` and
    # `shares:state_file` (the SG-1000 is the first machine to build with them). tools/z80_chain_state_selftest.py builds their checks, never in a game.
    'native/state_file_checks.c',
    # tools/disk_copies_selftest.py: the checks of the copies of written disks (native/disk_copies.inc, group shares:disk_copies),
    # never in a game.
    'native/disk_copies_checks.c',
    'native/z80_nmi_checks.c',                       # tools/z80_nmi_selftest.py: the chain's NMI acceptance against the reference CPU, never in a game
    'native/z80_ports_emit.c', 'native/z80_ports_checks.c',   # tools/z80_ports_selftest.py: 16-bit ports, emitter against reference, never in a game
    'native/zxs_machine/zxs_machine_checks.c',      # tools/zxs_machine_selftest.py: the ZX Spectrum core on authored images, never in a game
    'native/z80_costs_emit.c', 'native/z80_costs_checks.c',   # tools/z80_costs_selftest.py: a machine's instruction costs, emitter against reference, never in a game
    # tools/upd765_selftest.py and tools/cpc_hardware_selftest.py: the Amstrad CPC's chip checks, never in a game.
    'native/upd765/upd765_checks.c', 'native/cpc_machine/cpc_hardware_checks.c',
    'native/z80_learned_set_checks.c',   # tools/z80_learn_cap_selftest.py: the learned-window set has no bound, never in a game
    # Developer harnesses that no game build compiles (they were game inputs of every machine): the banked CPU's differential
    # vectors (tools/banked_vector_selftest.py), the pixel paths against their references (tools/pixel_optimization_selftest.py),
    # the POSIX file layer (tools/linux_sms_selftest.py) and the feedback recorder (tools/runtime_feedback_selftest.py).
    'native/banked_vectors.c', 'native/pixel_optimization_checks.c', 'native/platform_posix_checks.c',
    'native/runtime_feedback_checks.c',
    'native/tms9918_sprite_checks.c',   # tools/tms9918_sprite_selftest.py: the sprite-flicker switch, never in a game
    'native/z80_contention_checks.c',   # tools/z80_contention_selftest.py: contention, emitter against reference, never in a game
    'native/z80_contention_gate.c',   # tools/z80_contention_loop_selftest.py: an authored contention rule for the step loop's lines, never in a game
    # (the on-screen keypad of a gamepad player, native/hostkit/adapters/rrhk_keypad.inc, is the group `shares:hostkit_keypad` since the
    # ColecoVision, its first machine; tools/hostkit_keypad_selftest.py builds it around a fake machine, never into a game.)
    # tools/cart_save_selftest.py (the cartridge save file of the Mega Drive, the Super Nintendo and the PC Engine, on each machine's own
    # entry points with a stand-in memory): built for a check, never into a game.
    'native/cart_save_checks.c',
    # tools/amiga_vector_selftest.py (Moira and a native step against an independent corpus): built against the adapted vAmiga for a check,
    # never into a game (the folder's CMakeLists.txt does not build it).
    'native/amiga_machine/amiga_vector_checks.cpp',
    # tools/amiga_m68020_vectors.py (the Amiga 1200's 68EC020, Moira against Musashi on random instructions): built against the adapted
    # vAmiga and the workspace's copy of Musashi for a check, never into a game.
    'native/amiga_machine/m68020_vector_checks.cpp',
    # tools/megadrive_moira_vectors.py (Moira, built from the adapted vAmiga, against the Mega Drive's native 68000 steps on forms no fixture
    # holds): the maker is built against vAmiga for a check and the decimal check against the generated steps, never into a game.
    'native/amiga_machine/moira_vector_maker.cpp', 'native/md_bcd_checks.c', 'native/md_audio_locked_checks.c', 'native/md_shadow_checks.c',
    # tools/megadrive_rollback_selftest.py (the Mega Drive's multiplayer rollback snapshot, linked with a game build's objects): a check.
    'native/md_rollback_checks.c',
    # tools/amiga_blitter_selftest.py (the Blitter's specialised routines against vAmiga's microprogram): the same, a check, never in a game.
    'native/amiga_machine/amiga_blit_checks.cpp',
    # tools/amiga_display_selftest.py (Agnus and Denise recorded instruction by instruction and frame by frame, for the fast paths to come): the same, a check, never in a game.
    'native/amiga_machine/amiga_display_checks.cpp',
    # tools/amiga_rollback_selftest.py (a multiplayer session's in-process snapshot on an authored slave): the same, a check, never in a game.
    'native/amiga_machine/amiga_rollback_checks.cpp',
    # Stage 7's bus model in shadow (after 1.7.3): compiled into the display self-test and, on request (RR_AMIGA_SHADOW, off by default),
    # into a private reference player; never into a game while it controls nothing. It joins the Amiga's game files when it takes control.
    'native/amiga_machine/amiga_bus.h', 'native/amiga_machine/amiga_bus.cpp',
    # tools/atarist_vector_selftest.py (the ST's cycle-exact 68000 against an independent corpus): built against the adapted Hatari for a
    # check, never into a game (the folder's CMakeLists.txt does not build it).
    'native/atarist_machine/atarist_vector_checks.c',
    # tools/atarist_hardware_check.py (authored 68000 programs measured against the hardware's documentation): built for a check only.
    'native/atarist_machine/atarist_hardware_checks.c',
    # tools/atarist_snapshot_check.py (the in-process snapshot of the multiplayer rollback, proved with the same authored programs): built for a check only.
    'native/atarist_machine/atarist_snapshot_checks.c',
    # tools/snes_cpu_vector_selftest.py (65816 and SPC700 against an independent corpus): never built into a game.
    'native/snes_cpu/cpu_vector_checks.c', 'native/snes_cpu/spc_vector_checks.c',
    # tools/gba_vector_selftest.py (the engine's ARM interpreter and generated code against an independent corpus): built against the
    # staged engine for a check, never into a game.
    'native/gba_vector_checks/',
    # tools/psx_vector_selftest.py (Beetle's R3000A interpreter, the native steps and its GTE against independent corpora): compiled with
    # Beetle's cpu.c for a check, never into a game.
    'native/psx_vector_checks/',
    # The MSX hardware checks (authored programs against the documented TMS9918A, PSG, PPI and mappers, run by tools/msx_reference.py): a check only.
    'native/msx_machine/msx_hardware_checks.c',
    # The MSX2 fixtures (stage 6): the V9938's registers, modes and sprites and the MSX2 board, checked by hand-worked values.
    'native/msx_machine/msx2_checks_',
    # The MSX2+ fixtures: the V9958's registers, ID, scroll and YJK colours, checked by hand-worked values.
    'native/msx_machine/msx2plus_checks.c',
    # MSX-MUSIC's quiet step against emu2413's own sample, sample by sample (a check only; run again after a bump of emu2413).
    'native/msx_machine/msx_music_checks.c')

# The manifest: module names ('retrorecomp.x') and file paths below the bundle root,
# with the consoles that own each. A key is ALL, a tuple of console ids, or a name resolved from the profiles:
# 'family:rr16', 'family:host_kit', 'family:m68000', 'family:shell' (what the profiles declare: quick-state family, host-kit
# adapter, CPUs, the common player shell) and 'shares:<group>' (the machines whose profile lists the group in
# `stamp_groups`); a tuple may also mix console ids with those names (their union). A native file is owned by the machines
# whose build compiles, includes or reads it (tests/test_stamp_isolation.py derives that from the build lists and the
# includes and checks both ways). A machine joins a
# shared group by saying so in its profile, not by an edit here; its own files are one more tuple key.
# The machines built on the common player shell: the profile says so (`shell_notices`, False for a program that is not).
SHELL_FAMILY = tuple(profile.id for profile in ALL_PROFILES if profile.shell_notices)
_FAMILIES = {'family:rr16': RR16_FAMILY, 'family:host_kit': HOST_KIT_FAMILY, 'family:m68000': M68000_FAMILY,
             'family:shell': SHELL_FAMILY}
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
            owners = tuple(system for system in order if system in members)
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



INPUTS = _resolve({
    # (No licence file is listed below: the notices a game embeds come from the profiles, see _resolve.)
    ALL: (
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
        'native/hostkit/hostkit.h',
        'native/hostkit/hostkit_internal.h',
        'native/hostkit/hostkit_session.h',
        'native/hostkit/shell/rrhk_audio.c',
        'native/hostkit/shell/rrhk_events.c',
        'native/hostkit/shell/rrhk_input.c',
        'native/hostkit/shell/rrhk_main.c',
        'native/hostkit/shell/rrhk_menu.c',
        'native/hostkit/shell/rrhk_options.c',
        'native/hostkit/shell/rrhk_pointer.c',
        'native/hostkit/shell/rrhk_ring.c',
        'native/hostkit/shell/rrhk_session.inc',
        'native/hostkit/shell/rrhk_resume.inc',
        'native/hostkit/shell/rrhk_chat.inc',
        'native/hostkit/shell/rrhk_crt_shader.inc',
        'native/hostkit/shell/rrhk_crts.inc',
        'native/hostkit/shell/rrhk_mice.inc',
        'native/hostkit/shell/rrhk_timing.c',
        'native/hostkit/shell/rrhk_video.c',
        'native/audio_checks.c',
        'native/audio_cushion.h',
        'native/audio_filter.h',
        'native/audio_output.inc',
        'native/autofire.h',
        'native/display_settings.h',
        'native/display_settings_checks.c',
        'native/font10x20.h',
        'native/font6x10.h',
        'native/game_options.h',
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
        'retrorecomp.metadata',
        'retrorecomp.notices',
        'retrorecomp.packing',
        'retrorecomp.path_profiles',
        'retrorecomp.platforms',
        'retrorecomp.player_gamepad',
        'retrorecomp.publishing',
        'retrorecomp.resources',
        'retrorecomp.systems',
        'retrorecomp.systems.hooks',
        'retrorecomp.systems.lookup',
        'retrorecomp.systems.specs',
        'retrorecomp.toolchain',
        'retrorecomp.windows',
    ),
    # The runtime pieces every game built on the common player shell links (the shell's own files include them: rrhk_video.c
    # console16_video.h, rrhk_main.c embedded_resources.h and runtime_feedback_sdl.h; feedback.stage copies the recorder and
    # platform_io). Owned by the machines whose profile says they are built on the shell (`shell_notices`), not by a program
    # that is not (Adventure, ScummVM). Game role.
    'family:shell': (
        'native/console16_video.h',
        'native/embedded_resources.h',
        'native/platform_io.c',
        'native/platform_io.h',
        'native/runtime_feedback.c',
        'native/runtime_feedback.h',
        'native/runtime_feedback_sdl.h',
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
    ('md', 'snes', 'sms', 'gg'): (
        'native/planar_rows.h',
    ),
    # The engine, the runtime parts and the tools of the two Game Boy machines (the Color is a variant of the same modules).
    'shares:gameboy': (
        'native/gb_audio_checks.c',
        'native/gb_boundary_checks.c',
        'native/gb_digest.h',
        'native/gb_link.h',
        'native/gb_link_checks.c',
        'native/gb_machine_checks.c',
        'native/gb_ppu_object_span.h',
        'native/gb_ppu_span_checks.c',
        'native/gbc_hardware_checks.c',
        'native/gb_machine_state.h',
        'native/gb_latency_checks.cpp',
        'native/gb_ram_checks.c',
        'native/gb_ram_helpers.h',
        'native/gb_frame_trace.h',
        'native/gb_tick_checks.c',
        'native/gb_halt_checks.c',
        'native/gb_state_compare.h',
        'native/gb_wisdom_checks.c',
        'native/gb_tick_fast.h',
        'retrorecomp.gameboy',
        'retrorecomp.gameboy_boundary',
        'retrorecomp.gameboy_build',
        'retrorecomp.gameboy_coverage',
        'retrorecomp.gameboy_cartridge',
        'retrorecomp.gameboy_delivery',
        'retrorecomp.gameboy_hardware',
        'retrorecomp.gameboy_host',
        'retrorecomp.gameboy_runtime',
    ),
    ('gbc',): (
        'native/gbc_link_checks.c',
        'retrorecomp.gameboy_color_hardware',
        'retrorecomp.gbc_knowledge',
    ),
    ('nes',): (
        'native/nes_audio_checks.c',
        'native/nes_dense_checks.c',
        'native/nes_dense_codegen.inc',
        'native/nes_guarded_checks.c',
        'native/nes_live_codegen.inc',
        'native/nes_machine_checks.c',
        'native/nes_machine_state.inc',
        'native/nes_mmc1_checks.c',
        'native/nes_mapper_state.inc',
        'native/nes_ppu_checks.c',
        'native/nes_ppu_fast.inc',
        'native/nes_ppu_lazy.inc',
        'native/nes_apu_batch.inc',
        'native/nes_ram.inc',
        'native/nes_ram_sweep_checks.c',
        'native/nes_sprite_extra.inc',
        'native/nes_sprite_shift.h',
        'native/nes_state.c',
        'native/nes_windows_checks.c',
        'native/retro_nes.h',
        'retrorecomp.nes',
        'retrorecomp.nes_build',
        'retrorecomp.nes_catalog',
        'retrorecomp.nes_checks',
        'retrorecomp.nes_codegen',
        'retrorecomp.nes_machine',
        'retrorecomp.nes_optimization',
        'retrorecomp.nes_ram',
        'retrorecomp.nes_runtime',
        'retrorecomp.nes_state_layout',
    ),
    # The cartridge save file the machines with a battery or a backup unit share (the format of each is in its own *_battery.c /
    # pce_backup.c / msx_sram.c). Game role.
    ('md', 'snes', 'pce', 'pcecd', 'msx', 'msx2', 'msx2plus', 'sms', 'gg'): (
        'native/cart_save.c',
        'native/cart_save.h',
    ),
    ('md',): (
        'native/md_audio_bridge_checks.c',
        'native/md_audio_loop.inc',
        'native/md_audio_mix.h',
        'native/md_audio_mix_checks.c',
        'native/md_audio_resample.inc',
        'native/md_backend.c',
        'native/md_battery.c',
        'native/md_battery.h',
        'native/md_boundary_checks.c',
        'native/md_bus_checks.c',
        'native/md_bus_scheduler.h',
        'native/md_cart.h',
        'native/md_cart.inc',
        'native/md_cart_checks.c',
        'native/md_cycle_checks.c',
        'native/md_decode_dump.c',
        'native/md_dma_checks.c',
        'native/md_eeprom.h',
        'native/md_eeprom_checks.c',
        'native/md_exception_checks.c',
        'native/md_fifo_checks.c',
        'native/md_mapper_checks.c',
        'native/md_native_checks.c',
        'native/md_native_steps.h',
        'native/md_portable_state.inc',
        'native/md_prefetch_checks.c',
        'native/md_prefetch_plan_checks.c',
        'native/md_raster_checks.c',
        'native/md_read_checks.c',
        'native/md_sram_checks.c',
        'native/md_step_dispatch.c',
        'native/md_timing.h',
        'native/md_timing_checks.c',
        'native/md_vdp_batch_checks.c',
        'native/md_vdp_dma.h',
        'native/md_vdp_dma.inc',
        'native/md_vdp_fifo.h',
        'native/md_vdp_fifo.inc',
        'native/md_vdp_pixels.inc',
        'native/md_vdp_read.h',
        'native/md_vdp_read.inc',
        'native/md_video_checks.c',
        'native/md_ym_timers.h',
        'native/md_z80_bus.inc',
        'native/md_z80_checks.c',
        'native/md_z80_native.h',
        'native/md_z80_resume_checks.c',
        'native/md_z80_runtime.c',
        'retrorecomp.megadrive',
        'retrorecomp.megadrive_audio',
        'retrorecomp.megadrive_bus',
        'retrorecomp.megadrive_bus_rules',
        'retrorecomp.megadrive_cart',
        'retrorecomp.megadrive_cartridges',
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
        'retrorecomp.megadrive_z80_timing',
    ),
    # What the two cartridge readers of the 16-bit family share (the identity record, reading a file or a ZIP); each one's header
    # rules are its own (`megadrive_rom`, `snes_rom`). Game role.
    ('md', 'snes'): (
        'retrorecomp.cartridge16',
    ),
    ('snes',): (
        'native/snes_backend.c',
        # Below native/ in a folder of its own: the save-state key hashes the files directly below native/.
        'native/snes_cpu/interrupt_checks.c',
        'native/snes_battery.c',
        'native/snes_battery.h',
        'native/snes_bus.h',
        'native/snes_bus.inc',
        'native/snes_bus_checks.c',
        'native/snes_cart.h',
        'native/snes_cart_checks.c',
        'native/snes_chip_checks.c',
        'native/snes_dma.h',
        'native/snes_dma_checks.c',
        'native/snes_dsp1_projection.inc',
        'native/snes_dsp1_vectors.h',
        'native/snes_hdma.inc',
        'native/snes_cpu/machine_checks.c',
        'native/snes_native_checks.c',
        'native/snes_native_steps.h',
        'native/snes_ppu_bus.inc',
        'native/snes_ppu_bus_checks.c',
        'native/snes_ppu_cache.inc',
        'native/snes_ppu_cache_checks.c',
        'native/snes_spc_checks.c',
        'native/snes_spc_native.h',
        'native/snes_spc_runtime.c',
        'native/snes_superfx_checks.c',
        'native/snes_timing.h',
        'native/snes_timing_checks.c',
        'native/snes_video_checks.c',
        'retrorecomp.snes_bus',
        'retrorecomp.snes_cart',
        'retrorecomp.snes_chips',
        'retrorecomp.snes_multitap',
        'retrorecomp.snes_codegen',
        'retrorecomp.snes_dma',
        'retrorecomp.snes_evidence',
        'retrorecomp.snes_gsu',
        'retrorecomp.snes_knowledge',
        'retrorecomp.snes_ppu_bus',
        'retrorecomp.snes_rom',
        'retrorecomp.snes_routes',
        'retrorecomp.snes_spc',
        'retrorecomp.snes_timing',
        'retrorecomp.snes_video',
        'retrorecomp.supernintendo',
    ),
    ('ng',): (
        'assets/neogeo-catalogue.json',
        'native/neogeo_board_checks.c',
        'native/neogeo_code_view.inc',
        'native/neogeo_controls_checks.c',
        'native/neogeo_decode.c',
        'native/neogeo_fixmask.h',
        'native/neogeo_fixmask_checks.c',
        'native/neogeo_host.c',
        'native/neogeo_host.h',
        'native/neogeo_input.h',
        'native/neogeo_lithogen.c',
        'native/neogeo_lspc_checks.c',
        'native/neogeo_lspc_state.inc',
        'native/neogeo_m68000_checks.c',
        'native/neogeo_main.c',
        'native/neogeo_path_io.h',
        'native/neogeo_persistence.c',
        'native/neogeo_persistence.h',
        'native/neogeo_persistence_checks.c',
        'native/neogeo_reference.c',
        'native/neogeo_sound_checks.c',
        'native/neogeo_sprite_decode.h',
        'native/neogeo_sprite_scan.h',
        'native/neogeo_state.c',
        'native/neogeo_state_validate.c',
        'native/neogeo_timer_checks.c',
        'native/neogeo_ui_test.c',
        'native/neogeo_ym_checks.c',
        'native/neogeo_ym_state.inc',
        'native/neogeo_z80_checks.c',
        'native/neogeo_z80_native.h',
        'retrorecomp.neogeo',
        'retrorecomp.neogeo_catalogue',
        'retrorecomp.neogeo_conversion',
        'retrorecomp.neogeo_knowledge',
        'retrorecomp.neogeo_optimization',
        'retrorecomp.neogeo_persistence_checks',
        'retrorecomp.neogeo_state_checks',
        'retrorecomp.neogeo_validation',
    ),
    # The Commodore Amiga (experimental since 1.7.0): its converter modules, the WHDLoad resload layer
    # (MIT, our own), the vAmiga machine session (MPL-2.0 engine, patched at build time by amiga_vamiga) and its host-kit
    # adapter (host role: it is in HOST_NATIVE above). The profile module comes from the profile; the CPU chain, the
    # observed-code generator and the computer adapters it shares are named by its stamp_groups. The licence of the engine
    # is listed here, not under every console (that would move every host stamp).
    ('amiga', 'a1200'): (
        'native/amiga_machine/CMakeLists.txt',
        'native/amiga_machine/amiga_player.c',
        'native/amiga_machine/amiga_savefile.h',
        'native/amiga_machine/amiga_session.cpp',
        'native/amiga_machine/amiga_session.h',
        'native/amiga_machine/moira_map.cpp',
        'native/amiga_whdload/rr_decrunch.c',
        'native/amiga_whdload/rr_decrunch.h',
        'native/amiga_whdload/rr_resload.c',
        'native/amiga_whdload/rr_resload.h',
        'native/hostkit/adapters/rrhk_amiga.inc',
        'retrorecomp.amiga',
        'retrorecomp.amiga_codegen',
        'retrorecomp.amiga_translate',
        'retrorecomp.computer_routes',
        'retrorecomp.amiga_conversion',
        'retrorecomp.a1200_knowledge',
        'retrorecomp.amiga_kickstart',
        'retrorecomp.amiga_knowledge',
        'retrorecomp.amiga_lha',
        'retrorecomp.amiga_vamiga',
        'retrorecomp.amiga_vamiga_display',
        'retrorecomp.amiga_vamiga_session',
        'retrorecomp.amiga_whdload',
        'retrorecomp.m68020_lengths',
    ),
    # The Atari ST (supported since 1.7.5, open as experimental in 1.7.1): its converter modules, the machine session on Hatari (GPL-2.0 engine, patched at
    # build time by atarist_hatari), the libretro API header (MIT, vendored) and its host-kit adapter (host role: in HOST_NATIVE
    # above). The profile module comes from the profile; the computer adapter and the gates it shares come from stamp_groups.
    ('atarist',): (
        'native/atarist_machine/CMakeLists.txt',
        'native/atarist_machine/atarist_player.c',
        'native/atarist_machine/atarist_session.c',
        'native/atarist_machine/atarist_session.h',
        'native/atarist_machine/atarist_snapshot.h',
        'native/atarist_machine/libretro/libretro.h',
        'native/hostkit/adapters/rrhk_atarist.inc',
        'retrorecomp.atarist',
        'retrorecomp.atarist_codegen',
        'retrorecomp.atarist_conversion',
        'retrorecomp.atarist_disk',
        'retrorecomp.atarist_emutos',
        'retrorecomp.atarist_hatari',
        'retrorecomp.atarist_hatari_rollback',
        'retrorecomp.atarist_knowledge',
        'retrorecomp.atarist_notes',
        'retrorecomp.atarist_tos',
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
    # The ZX Spectrum (in development, stage 2): its converter modules (the snapshot reader, the ROM pin, the build, the routes, the
    # conversion), the machine (ULA, beeper, paging: our own C), the glue of the banked Z80 chain, the headless route, the player,
    # the native and reference runners the conversion builds to learn and compare, and the host-kit adapter (host role: in
    # HOST_NATIVE above, from the profile's host_adapter). The profile module comes from the profile, the ROMs' notice from its
    # notice_files; the Z80 chain, the AY-3-8910 and the computer adapter come from stamp_groups.
    ('zxs',): (
        'native/hostkit/adapters/rrhk_zxs.inc',
        'native/zxs_machine/zxs_cpu_start.inc',
        'native/zxs_machine/zxs_glue.inc',
        'native/zxs_machine/zxs_headless.inc',
        'native/zxs_machine/zxs_machine.c',
        'native/zxs_machine/zxs_machine.h',
        'native/zxs_machine/zxs_native_main.c',
        'native/zxs_machine/zxs_player.c',
        'native/zxs_machine/zxs_reference_main.c',
        'native/zxs_machine/zxs_tape.inc',
        'retrorecomp.zxs_build',
        'retrorecomp.zxs_conversion',
        'retrorecomp.zxs_roms',
        'retrorecomp.zxs_routes',
        'retrorecomp.zxs_snapshot',
        'retrorecomp.zxs_starts',
        'retrorecomp.zxs_tape',
    ),
    # The SG-1000 (experimental, developer only): its converter modules, the cartridge reader and the conversion, the machine (our own
    # C), the glue of the banked Z80 chain, the player (stage 3: the game's main and its quick states) and the native and reference
    # runners the conversion builds to compare. Its profile module and its host-kit adapter (host role: in HOST_NATIVE above) come
    # from the profile; the Z80 chain, the TMS9918A, the SN76489A and the gates come from stamp_groups.
    ('sg1000',): (
        'native/sg1000_machine/sg1000_glue.inc',
        'native/sg1000_machine/sg1000_headless.inc',
        'native/sg1000_machine/sg1000_machine.c',
        'native/sg1000_machine/sg1000_machine.h',
        'native/sg1000_machine/sg1000_native_main.c',
        'native/sg1000_machine/sg1000_player.c',
        'native/sg1000_machine/sg1000_reference_main.c',
        'retrorecomp.sg1000_build',
        'native/sg1000_machine/sg1000_state_file.inc',
        'retrorecomp.sg1000_conversion',
        'retrorecomp.sg1000_rom',
        'retrorecomp.sg1000_routes',
    ),
    # The ColecoVision (experimental, developer only, in development): its converter modules, the cartridge reader, the BIOS check and
    # the conversion. Its profile module comes from the profile; the Z80 chain, the TMS9918A, the SN76489A and the gates from stamp_groups.
    ('coleco',): (
        'native/coleco_machine/coleco_glue.inc',
        'native/coleco_machine/coleco_headless.inc',
        'native/coleco_machine/coleco_machine.c',
        'native/coleco_machine/coleco_machine.h',
        'native/coleco_machine/coleco_native_main.c',
        'native/coleco_machine/coleco_player.c',
        'native/coleco_machine/coleco_reference_main.c',
        'native/coleco_machine/coleco_state_file.inc',
        'retrorecomp.coleco_bios',
        'retrorecomp.coleco_build',
        'retrorecomp.coleco_conversion',
        'retrorecomp.coleco_rom',
        'retrorecomp.coleco_routes',
    ),
    # The Amstrad CPC (in development, developer only): its disk reader and firmware table, its chips (CRTC, Gate Array, PPI and
    # keyboard) and the uPD765 with the DSK / EXTENDED DSK reader (machine-neutral, the CPC its first user; the ZX Spectrum +3
    # would make it a shared group). The game (cpc_player.c) is built by developers only so far: these move only the CPC's own
    # stamp.
    ('cpc',): (
        'native/cpc_machine/cpc_boot_input.h',
        'native/cpc_machine/cpc_bus.h',
        'native/cpc_machine/cpc_crtc.c',
        'native/cpc_machine/cpc_crtc.h',
        'native/cpc_machine/cpc_gate_array.c',
        'native/cpc_machine/cpc_gate_array.h',
        'native/cpc_machine/cpc_glue.inc',
        'native/cpc_machine/cpc_headless.inc',
        'native/cpc_machine/cpc_machine.c',
        'native/cpc_machine/cpc_machine.h',
        'native/cpc_machine/cpc_native_main.c',
        'native/cpc_machine/cpc_player.c',
        'native/cpc_machine/cpc_reference_main.c',
        'native/cpc_machine/cpc_ppi.c',
        'native/cpc_machine/cpc_ppi.h',
        'native/cpc_machine/cpc_state.c',
        'native/cpc_machine/cpc_state_file.inc',
        'native/cpc_machine/cpc_state.h',
        'native/upd765/dsk_image.c',
        'native/upd765/dsk_image.h',
        'native/upd765/upd765.c',
        'native/upd765/upd765.h',
        'native/hostkit/adapters/rrhk_boot_keys.h',
        'native/hostkit/adapters/rrhk_cpc_keys.h',
        'retrorecomp.cpc_build',
        'retrorecomp.cpc_conversion',
        'retrorecomp.cpc_disk',
        'retrorecomp.cpc_firmware',
        'retrorecomp.cpc_keys',
        'retrorecomp.cpc_roms',
        'retrorecomp.cpc_routes',
        'retrorecomp.cpc_timing',
        'retrorecomp.state_envelope',     # the envelope's damaged states: the CPC its first user, the others move onto it later
    ),
    # The Nintendo 64 (experimental): its converter modules, the machine on Mupen64Plus-Next (GPL-2.0-or-later core, MIT ParaLLEl,
    # adapted at build time by n64_core), our MIT glue in place of the unmarked upstream files, the VR4300 hooks, the session and
    # the player, and its host-kit adapter (host role: in HOST_NATIVE above).
    ('n64',): (
        'native/hostkit/adapters/rrhk_n64.inc',
        'native/n64_machine/CMakeLists.txt',
        'native/n64_machine/glue/GLideN64_libretro.h',
        'native/n64_machine/glue/libretro_memory.h',
        'native/n64_machine/glue/libretro_private.h',
        'native/n64_machine/glue/osal_export.h',
        'native/n64_machine/glue/parallel.h',
        'native/n64_machine/glue/parallel_glue.cpp',
        'native/n64_machine/n64_cpu.c',
        'native/n64_machine/n64_cpu.h',
        'native/n64_machine/n64_player.c',
        'native/n64_machine/n64_session.cpp',
        'native/n64_machine/n64_session.h',
        'native/n64_machine/n64_stubs.c',
        'retrorecomp.n64',
        'retrorecomp.n64_conversion',
        'retrorecomp.n64_core',
        'retrorecomp.n64_native',
    ),
    ('x68',): (
        'native/hostkit/adapters/rrhk_x68k.inc',
        'native/x68000_machine/PROVENANCE.md',
        'native/x68000_machine/base74/alias/libretro/dswin.h',
        'native/x68000_machine/base74/alias/libretro/joystick.h',
        'native/x68000_machine/base74/alias/libretro/keyboard.h',
        'native/x68000_machine/base74/alias/libretro/mouse.h',
        'native/x68000_machine/base74/alias/m68000/musashi/m68k.h',
        'native/x68000_machine/base74/alias/x68k/x68kmemory.h',
        'native/x68000_machine/base74/alias/x68kmemory.h',
        'native/x68000_machine/base74/audio_mix.c',
        'native/x68000_machine/base74/bridge.c',
        'native/x68000_machine/base74/config.c',
        'native/x68000_machine/base74/cpu_bus.c',
        'native/x68000_machine/base74/fileio.c',
        'native/x68000_machine/base74/host_draw.c',
        'native/x68000_machine/base74/m68000/m68000.h',
        'native/x68000_machine/base74/mercury_absent.c',
        'native/x68000_machine/base74/musashi/m68kconf.h',
        'native/x68000_machine/base74/x11/common.h',
        'native/x68000_machine/base74/x11/dosio.h',
        'native/x68000_machine/base74/x11/dswin.h',
        'native/x68000_machine/base74/x11/fileio.h',
        'native/x68000_machine/base74/x11/joystick.h',
        'native/x68000_machine/base74/x11/juliet.h',
        'native/x68000_machine/base74/x11/keyboard.h',
        'native/x68000_machine/base74/x11/mmsystem.h',
        'native/x68000_machine/base74/x11/mouse.h',
        'native/x68000_machine/base74/x11/prop.h',
        'native/x68000_machine/base74/x11/status.h',
        'native/x68000_machine/base74/x11/timer.h',
        'native/x68000_machine/base74/x11/windows.h',
        'native/x68000_machine/base74/x11/windraw.h',
        'native/x68000_machine/base74/x11/winui.h',
        'native/x68000_machine/base74/x11/winx68k.h',
        'native/x68000_machine/colour.h',
        'native/x68000_machine/glue.h',
        'native/x68000_machine/glue_line.h',
        'native/x68000_machine/input.c',
        'native/x68000_machine/libretro_api.c',
        'native/x68000_machine/machine.c',
        'native/x68000_machine/provenance.json',
        'native/x68000_machine/state/legacy_stub.c',
        'native/x68000_machine/state/rr_state.c',
        'native/x68000_machine/state/rr_state.h',
        'native/x68000_machine/state/snapshot.c',
        'native/x68000_native/CMakeLists.txt',
        'native/x68000_native/guard_checks.c',
        'native/x68000_native/observe.c',
        'native/x68000_native/observe.h',
        'native/x68000_reference/CMakeLists.txt',
        'native/x68000_reference/audio_checks.c',
        'native/x68000_reference/audio_checks.h',
        'native/x68000_reference/check_compat.h',
        'native/x68000_reference/disk_checks.c',
        'native/x68000_reference/disk_checks.h',
        'native/x68000_reference/hardware_clock.c',
        'native/x68000_reference/hardware_clock.h',
        'native/x68000_reference/loading.h',
        'native/x68000_reference/media_session.c',
        'native/x68000_reference/media_session.h',
        'native/x68000_reference/mouse_games.json',
        'native/x68000_reference/payload.c',
        'native/x68000_reference/payload.h',
        'native/x68000_reference/probe.c',
        'native/x68000_reference/probe.h',
        'native/x68000_reference/reference_host.c',
        'native/x68000_reference/rtc_clock_shim.h',
        'native/x68000_reference/session_checks.c',
        'native/x68000_reference/session_checks.h',
        'native/x68000_reference/state_store.c',
        'native/x68000_reference/state_store.h',
        'native/x68000_reference/state_store_test.c',
        'native/x68000_reference/timing_checks.c',
        'native/x68000_reference/timing_checks.h',
        'native/x68000_reference/video_checks.c',
        'native/x68000_reference/video_checks.h',
        'retrorecomp.x68000',
        'retrorecomp.x68000_conversion',
        'retrorecomp.x68000_media',
        'retrorecomp.x68000_program',
        'retrorecomp.x68000_scan',
        'retrorecomp.x68_knowledge',
        'tools/x68000_base74.py',
        'tools/x68000_native.py',
        'tools/x68000_reference.py',
        'tools/x68000_reference_check.py',
        'tools/x68000_state_hardware.py',
    ),
    ('gba',): (
        'native/gba_driver.h',
        'native/gba_machine.cpp',
        'native/gba_machine.h',
        'retrorecomp.gba',
        'retrorecomp.gba_analysis',
        'retrorecomp.gba_build',
        'retrorecomp.gba_conversion',
        'retrorecomp.gba_engine',
        'retrorecomp.gba_knowledge',
        'retrorecomp.gba_link',
        'retrorecomp.gba_patches',
        'retrorecomp.gba_player',
    ),
    # The walk of a player's own record, shared by the two 68000 computers that keep one.
    # The driver of the qualified 68000 decoder tool (m68k_observed.build_decoder): the X68000 and the Atari ST build theirs from
    # it, and the words it counts become the game's opcode_lengths.h. Game role.
    ('x68', 'atarist'): (
        'native/x68000_native/decode.c',
    ),
    ('amiga', 'atarist'): (
        'retrorecomp.m68k_record_walk',
    ),
    # The libretro frontend's Vulkan side (1.7.7): moved out of the Nintendo 64's session, shared with the PlayStation's Vulkan
    # renderer.
    ('n64', 'psx'): (
        'native/libretro_vulkan_host.c',
        'native/libretro_vulkan_host.h',
    ),
    # The CPS-1 family: the CPS-2 is built from the same board model, host and pipeline, so both own these files.
    ('cps1', 'cps2'): (
        'assets/cps1-catalogue.json',
        'native/cps1_cps2_board.inc',
        'native/cps1_eeprom.c',
        'native/cps1_eeprom.h',
        'native/cps1_host.c',
        'native/cps1_host.h',
        'native/cps1_m68kconf.h',
        'native/cps1_machine.c',
        'native/cps1_machine.h',
        'native/cps1_main.c',
        'native/cps1_native.c',
        'native/cps1_native.h',
        'native/cps1_oki.c',
        'native/cps1_oki.h',
        'native/cps1_opm.cpp',
        'native/cps1_opm.h',
        'native/cps1_persistence.c',
        'native/cps1_persistence.h',
        'native/cps1_probe.c',
        'native/cps1_qsound.c',
        'native/cps1_qsound.h',
        'native/cps1_z80_native.h',
        'retrorecomp.capcom_catalogue',
        'retrorecomp.capcom_sets',
        'retrorecomp.cps1',
        'retrorecomp.cps1_board',
        'retrorecomp.cps1_build',
        'retrorecomp.cps1_catalogue',
        'retrorecomp.cps1_codegen',
        'retrorecomp.cps1_conversion',
        'retrorecomp.cps1_kabuki',
        'retrorecomp.cps1_knowledge',
        'retrorecomp.cps1_qsound',
    ),
    # What only the CPS-2 adds: its catalogue, its romset reader and the key decryption of its program.
    ('cps2',): (
        'assets/cps2-catalogue.json',
        'retrorecomp.cps2',
        'retrorecomp.cps2_catalogue',
        'retrorecomp.cps2_crypt',
        'retrorecomp.cps2_knowledge',
        'retrorecomp.cps2_tables',
    ),
    # The PC Engine (experimental, docs/PC_ENGINE.md): its reader, its report writer and the engine's notices.
    # Adventure (ScummVM): the GPL patch of the runtime and its notices are the game side of its exes (the runtime is the
    # machine, like native/x68000_machine); scummvm_build decides the runtime (build role, BUILD_MODULES).
    ('scummvm',): (
        'native/scummvm/LICENSE',
        'native/scummvm/README.md',
        'native/scummvm/patches/0001-retrorecomp-pack-launch-nodialog.patch',
        'native/scummvm/patches/0002-retrorecomp-options-page.patch', 'native/scummvm/patches/0003-retrorecomp-theme-colours.patch',
        'native/scummvm/patches/0004-retrorecomp-crt-looks.patch', 'native/scummvm/patches/0005-retrorecomp-game-profiles.patch',
                       'native/scummvm/patches/0006-retrorecomp-screen-effect-row.patch',
        'native/scummvm/libmad/md_size.diff', 'native/scummvm/libmad/length-check.patch',
        # (The CRT looks of patch 0004 are the host kit's own sources, put beside the patched ScummVM at build time
        # (scummvm_build.KIT_FILES): scanlines.h, scanline_sdl.h, rrhk_crts.inc and rrhk_crt_shader.inc are inputs of every machine.)
        'retrorecomp.scummvm_build',
        'retrorecomp.scummvm_disc',
        'retrorecomp.scummvm_export',
    ),
    # The machine of the PC Engine and of the PC Engine CD (docs/PC_ENGINE_CD.md): the bridge to the pinned engine, its snapshot, the
    # backup memory, our copies of six engine files and the build module. One machine, two kinds of media: no second copy.
    ('pce', 'pcecd'): (
        'native/hostkit/adapters/rrhk_pce.c',
        'native/pce_backup.c',
        'native/pce_backup.h',
        'native/pce_engine/block.cpp',
        'native/pce_engine/pcm.cpp',
        'native/pce_engine/raster.cpp',
        'native/pce_engine/runtime.cpp',
        'native/pce_engine/scanline.cpp',
        'native/pce_engine/video.cpp',
        'native/pce_machine.cpp',
        'native/pce_machine.h',
        'native/pce_machine_internal.hpp',
        'native/pce_snapshot.cpp',
        'native/pce_snapshot.h',
        'retrorecomp.pce_build',
    ),
    ('pce',): (
        'native/pce_main.c',
        'retrorecomp.pce_conversion',
        'retrorecomp.pce_knowledge',
        'retrorecomp.pce_rom',
    ),
    # The PC Engine CD (docs/PC_ENGINE_CD.md): its disc and System Card readers, the CHD reader, its input module and
    # its report writer. The disc reader of the CUE and ISO containers is the PlayStation's (shared below).
    ('pcecd',): (
        'native/pcecd_disc.cpp',
        'native/pcecd_disc.h',
        'native/pcecd_pack.c',
        'native/pcecd_pack.h',
        'retrorecomp.pcecd',
        'retrorecomp.pcecd_build',
        'retrorecomp.pcecd_card',
        'retrorecomp.pcecd_conversion',
        'retrorecomp.pcecd_disc',
        'retrorecomp.pcecd_routes',
    ),
    # The CUE and ISO reader of the PlayStation, which the PC Engine CD and the CD images of adventure games use too.
    ('psx', 'pcecd', 'scummvm'): (
        'retrorecomp.psx_disc',
    ),
    ('psx', 'pcecd'): (
        # the pure-Python CHD reader and its numbering of sectors (moved from pcecd_chd for the PlayStation's CHD discs)
        'retrorecomp.cd_chd',
    ),
    # The start chosen among variants played on the reference (route_start, lifted from pce_conversion on 12 November 2026):
    # the PC Engine and the MSX family call it.
    ('pce', 'pcecd', 'msx', 'msx2', 'msx2plus'): (
        'retrorecomp.route_start',
    ),
    # The Sony PlayStation (experimental, docs/PLAYSTATION.md): its disc and BIOS readers, its input module, the pack of the disc,
    # the preparation of the pinned Beetle PSX machine, the session that drives it and the machine's notices.
    ('psx',): (
        'native/psx_machine/CMakeLists.txt',
        'native/psx_machine/psx_main.c',
        'native/psx_machine/psx_observe.c',
        'native/psx_machine/psx_reference.c',
        'native/psx_machine/psx_session.c',
        'native/psx_machine/psx_session.h',
        # the resource layout of the Vulkan renderer's prebuilt shaders, in place of upstream's SPIRV-Cross (Apache-2.0)
        'native/psx_machine/psx_spirv_reflect.c',
        # HDR switched off for the Vulkan renderer (its upstream transform and tables are not compiled)
        'native/psx_machine/psx_hdr_none.c',
        # the one helper that sets an unusable save file aside (the memory card here); cart_save.c, the Atari ST and the
        # X68000 move to it in a later release, with identical results, and join its owners then
        'native/save_set_aside.c',
        'native/save_set_aside.h',
        'retrorecomp.psx',
        'retrorecomp.psx_beetle',
        'retrorecomp.psx_bios',
        'retrorecomp.psx_build',
        'retrorecomp.psx_conversion',
        'retrorecomp.psx_native',
        'retrorecomp.psx_knowledge',
        'retrorecomp.psx_pack',
        # the light gun of each port for the games that read one (a reviewed table by serial)
        'retrorecomp.psx_guns',
        # static candidates of the disc's code (trial of 28 November 2026; no conversion calls it yet)
        'retrorecomp.psx_static',
        # the converter's CHD reader (libchdr, the PC Engine CD's pin): a CHD's sectors for the game key and the disc pack
        'retrorecomp.chd_native',
    ),
    # The text of the three state rules of the MC68000 steps (LINK A7, UNLK A7, NEGX) is the Mega Drive's own: it is an input of the four
    # machines that apply it. It is listed with owners by id because the Mega Drive cannot join a shared group without editing its
    # profile, which would move its stamp; the three others take the module that applies it through `shares:m68000_state_rules`.
    ('cps1', 'md', 'ng', 'x68'): (
        'retrorecomp.megadrive_rules',
    ),
    # The Game Gear's Gear-to-Gear cable (docs/GAME_GEAR.md): the EXT port and its serial link, the checks of its model, and the
    # scheduler that runs two consoles in one process. Game role; the Master System does not own them.
    ('gg',): (
        'native/gg_ext.h',
        'native/gg_ext_checks.c',
        'native/gg_link.inc',
    ),
    # The Light Phaser catalogue of the Master System (`light_phaser_game`, `game_tags`); the 16-bit guns (`guns16`) reuse its
    # title normaliser. Game role.
    ('sms', 'gg', 'md', 'snes'): (
        'retrorecomp.peripherals',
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
        'native/sms_sprite_probe.c',
        'native/video_frame.h',
        'native/video_probe.c',
        'native/video_checks.c',
        'native/sms_cart_ram.inc',
        'native/video_mode4.inc',
        'profiles/example.sms.toml',
        'retrorecomp.sega_dumps',
        'retrorecomp.sega_evidence',
        # Their converter (moved out of core, which keeps what every machine shares).
        'retrorecomp.sega8_conversion',
        'retrorecomp.systems.game_gear',
        'retrorecomp.systems.master_system',
        'retrorecomp.validation',
    ),
    # The shell every converter shares (conversion_common) is under ALL above, with the host kit's shell (every console
    # links it; console16_video.h is included by the kit's video shell). Game role.
    'shares:guns16': (
        'retrorecomp.guns16',
    ),
    'shares:md_prefetch': (
        'native/md_prefetch.h',      # md_prefetch.inc includes it
        'native/md_prefetch.inc',
    ),
    'shares:megadrive_z80': (
        'retrorecomp.megadrive_z80',
    ),
    'shares:neogeo_native': (
        'native/neogeo_reference.h',      # neogeo_native.c includes it
        'native/neogeo_native.c',
        'native/neogeo_native.h',
    ),
    'shares:neogeo_build': (
        'retrorecomp.neogeo_build',
        'retrorecomp.neogeo_z80',
        'retrorecomp.zip_sets',
    ),
    'shares:megadrive_codegen': (
        'retrorecomp.megadrive_codegen',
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
    'shares:neogeo_codegen': (
        'retrorecomp.neogeo_codegen',
    ),
    # What the host kit's adapters of the disk computers share (the guest keyboard, the captured mouse, the floppy drives...), included by each adapter. Host role.
    'shares:hostkit_computer': (
        'native/hostkit/adapters/rrhk_computer.inc',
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
    # One adapter text in the five game languages, read for the current game language (docs/HOST_KIT.md 2.6): header only, included by
    # the adapters whose own words are not in the catalogue yet; hashed by the machines that include it (the ColecoVision, through the
    # on-screen keypad; the Amstrad CPC; the MSX family, its sprite option's row). Host role (in HOST_NATIVE above).
    'shares:hostkit_text': (
        'native/hostkit/adapters/rrhk_text.h',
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
    # The copies of the disks a game writes, kept beside the game (native/disk_copies.inc): the Amstrad CPC first, the MSX2+ later
    # with a proof that its files stay the same. Game role.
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
        # The banked Z80 chain's emitter and step loop (z80_chain.banked_emitter, banked_runtime), the learned-window set
        # learning.c and the chain's glue include, and the stereo filter the chain's adapters include through audio_output.inc.
        # Game role.
        'native/banked_emitter.inc',
        'native/banked_runtime.inc',
        'native/stereo_fir.h',
        'native/z80_learned_set.h',
        'retrorecomp.cpu',
        'retrorecomp.z80_chain',
        # The Z80's bus cycles per encoding (the ULA contention's data, checked by tools/z80_timing_vectors.py).
        'retrorecomp.z80_timing',
        # Its evaluator: the delay a machine's contention rule adds, rendered into the bodies and the reference (z80_timed.py).
        'retrorecomp.z80_timed',
    ),
    'family:rr16': (
        'native/console16_main.c',
        'native/console16_state.c',
        'native/console16_state.h',
        'native/gun16.c',
        'native/gun16.h',
        'native/gun16_checks.c',
        'native/retro_console16.h',
        'retrorecomp.console16',
        'retrorecomp.console16_optimization',
        'retrorecomp.console16_state',
        'retrorecomp.gun16_runtime',
        'retrorecomp.systems.console16',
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
        'native/md_exception_decode.h',
        'retrorecomp.m68000',
    ),
})
