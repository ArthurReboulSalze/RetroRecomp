"""The tracked files that are deliberately in no stamp (docs/STANDARDS.md rule 5), as data.

Moved from `stamp_inputs` (which re-exports `NOT_INPUTS`) to keep that module readable. Like it, this module defines
the stamps and is an interface module no stamp hashes: declaring a file out moves no stamp by itself, and
tests/test_stamp_inputs.py fails for a tracked file that is neither listed nor declared here.
"""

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
    # A game built once more for the Android app (retrorecomp/android_build.py): no game of the PC reads them, so no stamp of theirs moves.
    # A phone's game has a mark of its own, which hashes them (android_build.made).
    'assets/android/',
    'licenses/android.md',                          # shown by the app and packed in its kit
    # The bundle's launcher (retrorecomp/bundle.py builds it with the converter's toolchain, docs/BUNDLES.md): it is put in front of
    # the games of a bundle, never compiled into a game, and a bundle records its own stamp (bundle.launcher_stamp).
    'native/bundle/bundle_launcher.c',
    # The same for a whole disc at once, by several threads (retrorecomp/disc_digests.py): the same digest, in the converter only.
    'native/disc_stream/disc_stream.c',
    'native/disc_pack_checks.c',                    # tools/disc_pack_selftest.py: prints what the pack reader reads, never in a game
    'native/saturn_machine/saturn_disc_checks.c',   # tools/saturn_disc_selftest.py: the disc a game holds against the engine's reader, never in a game
    # The converter's helper that writes a game's disc out again, to take an original back from its export (retrorecomp/disc_unpack.py):
    # it runs in the converter only, around the reader the game already has; no game compiles it.
    'native/disc_pack_unpack.c',
    'native/neogeo_unprepare.c',                    # the same for a Neo Geo romset (retrorecomp/neogeo_unprepare.py), around the pinned loader
    'native/neogeo_unprepare_checks.c',             # tools/neogeo_unprepare_selftest.py
    'assets/Retro-Recomp-banner.png', 'assets/Retro-Recomp-consoles.png',
    # The front-end's picture for a game whose machine has no icon (gui/src/wall_app.rs): read by the interface only.
    'assets/Retro-Recomp-cartridge.png',
    'assets/RetroRecomp-UI-JP.otf', 'assets/RetroRecomp-UI-SC.otf', 'assets/RetroRecomp-Mono.ttf', 'assets/board-',
    # Discord's white symbol on the toolbar's Discord button (gui_icons.discord_picture): read by the interface only.
    'assets/discord-symbol-white.png',
    # The logo in Help and the credits, which the window colours as its theme: read by the interface only.
    'assets/Retro-Recomp-mark.png',
    # NeoFree BIOS's logo on the question about the Neo Geo's BIOS (gui/src/firmware_app.rs): read by the interface only.
    'assets/neofree-bios-logo.png',
    # emibios's logo on the same question about the Game Boy Advance's.
    'assets/emibios-logo.png',
    'assets/compilation-knowledge.json.gz', 'assets/cover-references.json', 'assets/font-coverage.json',
    # The window's conversion time estimates (time_estimates.py): read by the interface only.
    'assets/conversion-times.json',
    # Retro-Anvil's record of the pinned upstream trees (retrorecomp/anvil_git.py): it lets a computer without git check out
    # the same files git would; it never says which revision a game uses (the modules' pins do) and puts nothing in a game.
    'assets/anvil-sources.json',
    # The front-ends' ROM folder names (rom_folder_map.py): read by the converter only.
    'assets/rom-folders.json',
    # Each release's role stamps (compatibility.py, tools/release_stamps.py): read by the library only.
    'assets/release-stamps.json',
    # NeoFree BIOS, the free system ROM of the Neo Geo (neogeo_neofree.py). The identity of the archive a game is made with is in that
    # game's own request, so another release of it moves nothing of a game made with a player's own BIOS.
    'assets/neofree-bios/neofree-bios-0.3.2.zip',
    # emibios, the free BIOS of the Game Boy Advance (gba_emibios.py), and its source: the same for a game made with a player's own.
    'assets/emibios/emibios-0.2.2.bin', 'assets/emibios/emibios-0.2.2-src.tar.xz',
    'assets/credits/', 'assets/locales/', 'assets/tools/',
    # emu2413's own licence file, kept beside the vendored sources (its text is licenses/emu2413.md, which games embed).
    'native/msx_machine/emu2413/LICENSE',
    'licenses/upx-5.3.1-src.tar.xz',
    # Notices of the converter's own distribution (its Python runtime, its interface fonts, its Linux desktop parts) and of
    # development test vectors: no game embeds them, so they move no game's stamp. A notice a game embeds is declared on
    # its machine's profile instead (`notice_files`), and is then a host input of that machine only.
    'licenses/ShareTechMono.md', 'licenses/Linux-desktop.md', 'licenses/Noto.md', 'licenses/OpenSSL.md', 'licenses/Pillow.md', 'licenses/PyInstaller-hooks.md',
    'licenses/cryptography.md',
    'licenses/PyInstaller.md', 'licenses/Python.md', 'licenses/Rust-window.md', 'licenses/zlib-ng.md', 'licenses/zlib.md',
    'licenses/SingleStepTests-z80.md', 'licenses/SingleStepTests-m68000.md',
    # The SM83 vectors are fetched for development tests and never shipped: their licence and their line in the upstream table move no stamp.
    'licenses/SingleStepTests-sm83.md', 'licenses/SingleStepTests-huc6280.md',
    # The m68k-recomp-core author's permission for the Atari ST (13 Nov 2026): a document of the repository, embedded in no game.
    'licenses/m68k-recomp-core-atari-st-permission.md',
    # The same author's permission for the PlayStation's second core and the Saturn (30 Dec 2026): a document of the repository, embedded in no game.
    'licenses/psxrecomp-saturnllr-permission.md',
    # The notice of four rules of the CD-i's converter: embedded in no game.
    'licenses/m68k-recomp-core-scc68070.md', 'licenses/xdms.md',
    # The PlayStation's core in development (psxr_engine.py): no game embeds it yet.
    'licenses/psxrecomp.md',
    # The chips of the Amiga's core in development: their own tests and comparison with vAmiga, never in a game.
    'native/amiga_chips/README.md', 'native/amiga_chips/tests/',
    'native/amiga_chips/check/CMakeLists.txt',
    'native/amiga_chips/check/aga_alice.cpp',
    'native/amiga_chips/check/aga_colours.h',
    'native/amiga_chips/check/aga_lisa.cpp',
    'native/amiga_chips/check/aga_lisa_scenes.h',
    'native/amiga_chips/check/aga_machine.cpp',
    'native/amiga_chips/check/aga_oracle.h',
    'native/amiga_chips/check/aga_scenes.h',
    'native/amiga_chips/check/agnus.cpp',
    'native/amiga_chips/check/blitter.cpp',
    'native/amiga_chips/check/cia.cpp',
    'native/amiga_chips/check/cias.cpp',
    'native/amiga_chips/check/colours.h',
    'native/amiga_chips/check/cpu68000/hooks.h',
    'native/amiga_chips/check/cpu68000/host.cpp',
    'native/amiga_chips/check/cpu68000/host.h',
    'native/amiga_chips/check/cpu68000/host1200.cpp',
    'native/amiga_chips/check/cpu68000/host1200.h',
    'native/amiga_chips/check/denise.cpp',
    'native/amiga_chips/check/denise_scenes.h',
    'native/amiga_chips/check/bent.h',
    'native/amiga_chips/check/disks.h',
    'native/amiga_chips/check/floppy.py',
    'native/amiga_chips/check/games.py',
    'native/amiga_chips/check/images.cpp',
    'native/amiga_chips/check/machine.cpp',
    'native/amiga_chips/check/oracle.h',
    'native/amiga_chips/check/paula.cpp',
    'native/amiga_chips/check/paula_scenes.h',
    'native/amiga_chips/check/programs.h',
    'native/amiga_chips/check/run.py',
    'native/amiga_chips/check/scenes.h',
    'native/amiga_chips/check/speed.cpp',
    'native/amiga_chips/check/vamiga_last_word.cpp',
    # tools/cdi_translate_selftest.py: the checking build of the CD-i's translated regions, never in a game.
    'native/cdi_machine/cdi_regions_check.inc', 'native/cdi_translate_checks.inc',
    # The older harnesses of tools/megadrive_*_selftest.py, neogeo_*_selftest.py, gameboy_*_selftest.py and gg_ext_selftest.py, game inputs until 1.15.7:
    # no game build compiles them and no converter module names them, so a stronger self-test moves no stamp and no quick-state key.
    # Mega Drive and 32X:
    'native/md_audio_bridge_checks.c', 'native/md_audio_mix_checks.c', 'native/md_boundary_checks.c', 'native/md_bus_checks.c',
    'native/md_cart_checks.c', 'native/md_cycle_checks.c', 'native/md_dma_checks.c', 'native/md_eeprom_checks.c', 'native/md_exception_checks.c',
    'native/md_fifo_checks.c', 'native/md_mapper_checks.c', 'native/md_native_checks.c', 'native/md_prefetch_checks.c',
    'native/md_prefetch_plan_checks.c', 'native/md_raster_checks.c', 'native/md_read_checks.c', 'native/md_sram_checks.c',
    'native/md_timing_checks.c', 'native/md_vdp_batch_checks.c', 'native/md_video_checks.c', 'native/md_z80_checks.c',
    'native/md_z80_resume_checks.c',
    # Neo Geo:
    'native/neogeo_board_checks.c', 'native/neogeo_controls_checks.c', 'native/neogeo_fixmask_checks.c', 'native/neogeo_lspc_checks.c',
    'native/neogeo_m68000_checks.c', 'native/neogeo_persistence_checks.c', 'native/neogeo_sound_checks.c', 'native/neogeo_timer_checks.c',
    'native/neogeo_ym_checks.c', 'native/neogeo_z80_checks.c',
    # Game Boy and Game Boy Color (gb_state_compare.h is included by two of them only):
    'native/gb_audio_checks.c', 'native/gb_boundary_checks.c', 'native/gb_halt_checks.c', 'native/gb_link_checks.c', 'native/gb_machine_checks.c',
    'native/gb_ppu_span_checks.c', 'native/gb_ram_checks.c', 'native/gb_tick_checks.c', 'native/gb_wisdom_checks.c', 'native/gb_latency_checks.cpp',
    'native/gbc_hardware_checks.c', 'native/gbc_link_checks.c', 'native/gb_state_compare.h',
    # Game Gear:
    'native/gg_ext_checks.c',
    # Developer harnesses (tools/cps1_vector_selftest.py, tools/cps1_z80_vector_selftest.py, tools/neogeo_vector_selftest.py,
    # tools/neogeo_z80_vector_selftest.py, tools/cps1_kabuki_selftest.py, tools/cps1_eeprom_selftest.py, tools/cps1_qsound_selftest.py,
    # tools/cps1_persistence_selftest.py, tools/x68000_vector_selftest.py, tools/gameboy_sm83_vector_selftest.py, tools/pce_huc6280_vector_selftest.py, tools/pce_huc6280_native_vector_selftest.py): never built
    # into a game, so they move no stamp.
    'native/cps1_vector_checks.c', 'native/cps1_z80_vector_checks.c', 'native/neogeo_vector_checks.c',
    # tools/xboard_chips_selftest.py and tools/sega_math_selftest.py: hand-worked values of the chips; tools/sega_cabinet_probe.py: the headless runner; never in a game
    'native/sega_xboard_chip_checks.c', 'native/sega_math_checks.c', 'native/sega_cabinet_probe.c', 'native/sega_yboard_chip_checks.c',
    'native/m68000_board_checks.c', 'native/m68000_board_forms_checks.c',       # tools/m68000_boards_selftest.py: authored order programs, every form; never in a game
    'native/neogeo_z80_vector_checks.c', 'native/cps1_kabuki_checks.c',
    'native/cps1_eeprom_checks.c', 'native/cps1_qsound_checks.c', 'native/cps1_persistence_checks.c',
    'native/x68000_vector_checks.c', 'native/gb_sm83_vector_checks.c', 'native/pce_huc6280_vector_checks.cpp',
    'native/pce_huc6280_native_checks.cpp', 'native/pce_snapshot_checks.cpp',
    'native/pcecd_disc_checks.cpp',                 # tools/pcecd_disc_selftest.py: the disc provider against two readers, never in a game
    'native/pcecd_mame_probe.cpp',                  # tools/pcecd_mame_compare.py: the drive against MAME, never in a game
    'native/msx_machine/msx_drive_state_checks.c',  # tools/msx_drive_state_selftest.py: a quick state and the disk in the drive, never in a game
    'native/msx_machine/msx_fdc_checks.c',          # tools/msx_fdc_selftest.py: the disk controller's checks, never in a game
    # The box filter of the sound chips (levels over guest cycles to samples): its header is the group `shares:audio_box` (the SG-1000 is the
    # first machine to build with it). tools/audio_box_selftest.py builds its checks, never in a game.
    'native/audio_box_checks.c',
    # The checks of the arcade boards' neutral chips (tools/upd7759_selftest.py, sega_chips_selftest.py, ym_opn_selftest.py), never in a game.
    'native/upd7759_checks.c', 'native/sega_chip_checks.c', 'native/ym_opn_checks.cpp', 'native/sega_protection_checks.c',
    # tools/sega16_selftest.py and tools/sys16_probe.py: the checks of the mapper and of the picture, and the reference program, never in a game
    'native/sega16_checks.c', 'native/sys16_probe.c', 'native/sys16_probe_guns.h',
    'native/arcade_player/arcade_saves_checks.c',    # tools/arcade_saves_selftest.py: the cabinet's save file with a stand-in board
    'native/arcade_player_checks.c',                # tools/arcade_player_selftest.py: the core of the shared arcade player with a made-up board, never in a game
    'native/z80_board_checks.c',                    # tools/z80_boards_selftest.py: the checks of the boards' sound Z80, never in a game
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
    # The Sega System 32's development programs: the V60's checks (tools/sys32_v60_selftest.py) and the headless runner (tools/sys32_probe.py).
    'native/sys32_machine/sys32_v60_checks.cpp', 'native/sys32_machine/sys32_probe.c',
    'native/konami_machine/konami_probe.c',         # tools/konami_mame_compare.py: the board without a window, never in a game
    'native/konami_machine/konami_chip_checks.c',   # tools/konami_chips_selftest.py: the Konami chips on authored data, never in a game
    'native/gx400_machine/gx400_chip_checks.c',     # tools/gx400_chips_selftest.py: the VLM5030 and the picture of the GX400 boards on authored data, never in a game
    'native/mitchell_machine/mitchell_board_checks.c',   # tools/mitchell_board_selftest.py: Mitchell's board on authored data, never in a game
    # The SH-2 chain's self-test (tools/sh2_chain_selftest.py): the checks and the decoder dump, never in a game
    'native/sh2_chain/sh2_chain_checks.c',
    'native/sh2_chain/sh2_decode_dump.c',
    'native/sh2_chain/sh2_onchip_checks.c',
    'native/s32x_machine/s32x_board_checks.c',      # tools/s32x_board_selftest.py: the adapter on an authored cartridge, never in a game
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
    # tools/amiga_cd32_pad_selftest.py (the CD32 pad's seven buttons read through an authored slave): the same, a check, never in a game.
    'native/amiga_machine/amiga_cd32_pad_checks.cpp',
    'native/amiga_cd32/akiko_checks.cpp',
    'native/amiga_cdtv/cdtv_checks.cpp',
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
