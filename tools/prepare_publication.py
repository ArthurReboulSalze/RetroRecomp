"""Prepare and audit public sources and converter releases; never upload them."""
from __future__ import annotations

import argparse
import hashlib
import json
import marshal
import os
from pathlib import Path
import re
import shutil
import tempfile
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import __version__ as VERSION
PUBLIC_FILES = tuple("""
retrorecomp/x68000.py retrorecomp/x68000_media.py retrorecomp/x68000_conversion.py
retrorecomp/systems/x68000.py docs/X68000.md
retrorecomp/gba.py retrorecomp/gba_conversion.py retrorecomp/systems/gba.py
retrorecomp/gba_analysis.py retrorecomp/gba_build.py retrorecomp/gba_engine.py retrorecomp/gba_patches.py docs/GAME_BOY_ADVANCE.md docs/GAME_BOY_COLOR.md
retrorecomp/gba_player.py native/gba_driver.h native/gba_machine.cpp native/gba_machine.h native/hostkit/adapters/rrhk_gba.c
tests/test_gba_profile.py tests/test_gba_conversion.py tests/test_gba_player.py licenses/gbarecomp.md
retrorecomp/gba_knowledge.py retrorecomp/gba_link.py tests/test_gba_link.py tests/test_gba_knowledge.py tools/gba_bogus_rows_audit.py tests/test_gba_bogus_rows_audit.py
tools/gba_hardware_selftest.py tests/test_gba_hardware_selftest.py tools/gba_upstream_fixes_selftest.py tests/test_gba_upstream_fixes.py tools/gba_bridge_selftest.py tests/test_gba_bridge_selftest.py tools/gba_irq_return_selftest.py tests/test_gba_irq_return_selftest.py
tools/fetch_gba_vectors.py tools/gba_vector_selftest.py tests/test_gba_vector_selftest.py tools/gba_fresh_process.py tests/test_gba_fresh_process.py tools/gba_routes/advance_wars_field_training.keys tools/gba_routes/metroid_fusion_new_game.keys tools/gba_routes/sonic_advance_2_save_show.keys tools/gba_routes/sonic_advance_2_save_write.keys tools/gba_routes/wario_land_4_entry_passage.keys tools/gba_routes/pokemon_emerald_new_game_house.keys tools/gba_routes/minish_cap_new_file_home.keys tools/gba_routes/golden_sun_new_game_vale.keys tools/gba_routes/pokemon_emerald_save_write.keys tools/gba_routes/pokemon_emerald_save_show.keys tools/gba_routes/pokemon_ruby_new_game_house.keys tools/gba_routes/mario_and_luigi_superstar_saga_new_game_toad.keys tools/gba_routes/mario_kart_super_circuit_first_race.keys tools/gba_routes/mega_man_zero_3_new_game_first_stage.keys tools/gba_routes/crazy_taxi_catch_a_ride_driving.keys tools/gba_routes/minish_cap_save_show.keys tools/gba_routes/f_zero_maximum_velocity_save_write.keys tools/gba_routes/f_zero_maximum_velocity_save_show.keys tools/gba_routes/minish_cap_walk_in_the_house.keys tools/gba_routes/mario_kart_super_circuit_long_race.keys tools/gba_routes/crazy_taxi_catch_a_ride_long_drive.keys tools/gba_routes/golden_sun_vale_walk.keys tools/gba_route_captures.py tests/test_gba_route_captures.py
tools/fetch_psx_vectors.py tools/psx_vector_selftest.py tests/test_psx_vector_selftest.py native/psx_vector_checks/psx_vectors.c tools/psx_hardware_selftest.py native/psx_vector_checks/psx_hardware.c tests/test_psx_hardware_selftest.py tools/psx_spirv_reflect_selftest.py tests/test_psx_spirv_reflect.py tests/test_psx_beetle.py tests/test_psx_trace.py tools/psx_route_captures.py tools/psx_saves_check.py tools/psx_routes/wipeout2097_save.inputs tools/psx_routes/wipeout2097_load.inputs tools/psx_routes/gt2_load.inputs retrorecomp/console16_states.py tests/test_psx_states.py
native/gba_vector_checks/ss_common.h native/gba_vector_checks/ss_gen.cpp native/gba_vector_checks/ss_run.cpp
native/gba_vector_checks/ss_interp.cpp
retrorecomp/pce_rom.py retrorecomp/pce_conversion.py retrorecomp/route_start.py retrorecomp/pce_knowledge.py retrorecomp/systems/pc_engine.py
retrorecomp/disc_pack.py retrorecomp/disc_encoder.py native/disc_pack_sector.c native/disc_pack_sound.c native/disc_pack_encoder/disc_pack_encoder.c tests/test_disc_encoder.py native/disc_pack.c native/disc_pack.h native/disc_pack_checks.c tests/test_disc_pack.py tools/disc_pack_selftest.py
retrorecomp/cdi.py retrorecomp/cdi_conversion.py retrorecomp/cdi_disc.py retrorecomp/cdi_rom.py retrorecomp/systems/philips_cdi.py tests/test_cdi_disc.py docs/CDI.md
retrorecomp/cdi_engine.py tests/test_cdi_engine.py licenses/cdipc.md native/cdi_machine/cdi_access.inc native/cdi_machine/cdi_disc.c native/cdi_machine/cdi_dvc_absent.c native/cdi_machine/cdi_machine.c native/cdi_machine/cdi_machine.h
retrorecomp/cdi_dvc.py native/cdi_machine/cdi_dvc_state.h native/cdi_machine/cdi_dvc_state.inc native/cdi_machine/cdi_dvc_state_video.inc
native/cdi_machine/cdi_dvc_state_audio.inc native/cdi_machine/cdi_dvc_idct.inc native/cdi_machine/cdi_dvc_audio_tables.inc
retrorecomp/cdi_translate.py tools/cdi_translate_selftest.py tools/cdi_vector_selftest.py tests/test_cdi_translate.py native/cdi_machine/cdi_regions.h native/cdi_machine/cdi_regions.inc
native/cdi_machine/cdi_regions_check.inc native/cdi_translate_checks.inc licenses/m68k-recomp-core-scc68070.md
retrorecomp/cdi_codegen.py tests/test_cdi_codegen.py native/cdi_machine/cdi_steps.c native/cdi_machine/cdi_steps.h retrorecomp/cdi_build.py retrorecomp/cdi_static.py
native/cdi_machine/cdi_game.c native/cdi_machine/cdi_host.h native/hostkit/adapters/rrhk_cdi.c tests/test_cdi_conversion.py
retrorecomp/pcecd.py retrorecomp/pcecd_build.py retrorecomp/pcecd_card.py retrorecomp/cd_chd.py retrorecomp/disc_zip.py retrorecomp/pcecd_conversion.py retrorecomp/pcecd_disc.py retrorecomp/systems/pc_engine_cd.py
tests/test_pcecd_disc.py tests/test_disc_zip.py tests/test_pcecd_build.py tests/test_pcecd_routes.py retrorecomp/pcecd_routes.py tools/pcecd_fallback_cost.py docs/PC_ENGINE_CD.md native/hostkit/adapters/rrhk_pcecd.c native/pcecd_disc.cpp native/pcecd_disc.h native/pcecd_pack.c native/pcecd_pack.h native/pcecd_disc_checks.cpp tools/pcecd_disc_selftest.py tools/pcecd_snapshot_selftest.py tools/pcecd_multitap_probe.py native/pcecd_mame_probe.cpp tools/pcecd_mame_compare.py
licenses/pcenginerecomp.md licenses/libchdr.md licenses/disc-decoders.md tests/test_pc_engine.py docs/PC_ENGINE.md
native/pce_engine/adpcm.cpp native/pce_engine/block.cpp native/pce_engine/cdda.cpp native/pce_engine/pcm.cpp native/pce_engine/raster.cpp native/pce_engine/runtime.cpp native/pce_engine/scanline.cpp native/pce_engine/scsi.cpp native/pce_engine/video.cpp retrorecomp/pce_build.py native/pce_main.c native/pce_machine.cpp native/pce_machine.h native/pce_machine_internal.hpp native/pce_snapshot.cpp native/pce_snapshot.h
native/pce_backup.c native/pce_backup.h
native/cart_save.c native/cart_save.h native/cart_save_checks.c tools/cart_save_selftest.py native/save_set_aside.c native/save_set_aside.h
native/hostkit/adapters/rrhk_pce.c
retrorecomp/systems/scummvm.py retrorecomp/scummvm_build.py retrorecomp/scummvm_disc.py retrorecomp/scummvm_export.py docs/SCUMMVM.md
native/scummvm/LICENSE native/scummvm/README.md native/scummvm/patches/0001-retrorecomp-pack-launch-nodialog.patch native/scummvm/patches/0002-retrorecomp-options-page.patch native/scummvm/patches/0003-retrorecomp-theme-colours.patch native/scummvm/patches/0004-retrorecomp-crt-looks.patch native/scummvm/patches/0005-retrorecomp-game-profiles.patch native/scummvm/patches/0006-retrorecomp-screen-effect-row.patch native/scummvm/patches/0007-retrorecomp-crt-light.patch native/scummvm/patches/0008-retrorecomp-settings-switch-row.patch native/scummvm/patches/0009-retrorecomp-f3-looks.patch native/scummvm/patches/0010-retrorecomp-style-order.patch native/scummvm/libmad/md_size.diff native/scummvm/libmad/length-check.patch
licenses/scummvm.md licenses/freetype.md licenses/audio-decoders.md tools/build_scummvm_source_archive.py tests/test_scummvm_export.py
retrorecomp/psx.py retrorecomp/psx_bios.py retrorecomp/psx_disc.py retrorecomp/systems/psx.py
retrorecomp/chd_native.py native/chd_sectors/chd_sectors.c retrorecomp/disc_digests.py native/disc_stream/disc_stream.c tests/test_disc_digests.py tests/test_psx_chd.py
retrorecomp/psx_static.py tests/test_psx_static.py
retrorecomp/psx_guns.py tests/test_psx_guns.py retrorecomp/psx_cards.py tests/test_psx_cards.py tests/test_psx_disc_sets.py
tests/test_psx_disc.py tests/test_psx_pack.py tests/test_psx_native.py tests/test_psx_adapter.py tests/test_psx_knowledge.py docs/PLAYSTATION.md retrorecomp/psx_beetle.py retrorecomp/psx_pack.py licenses/beetle-psx.md
native/psx_machine/CMakeLists.txt native/psx_machine/psx_session.c native/psx_machine/psx_session.h native/psx_machine/psx_reference.c native/psx_machine/psx_spirv_reflect.c native/psx_machine/psx_hdr_none.c
native/psx_machine/psx_main.c native/psx_machine/psx_observe.c retrorecomp/psx_native.py retrorecomp/psx_knowledge.py retrorecomp/psx_build.py native/hostkit/adapters/rrhk_psx.c retrorecomp/psx_conversion.py
tests/test_x68000_availability.py tests/test_x68000_mouse.py tests/test_x68000_pad_keys.py tests/test_x68000_native_forms.py
native/x68000_machine/base74/alias/libretro/dswin.h
native/x68000_machine/base74/alias/libretro/joystick.h
native/x68000_machine/base74/alias/libretro/keyboard.h
native/x68000_machine/base74/alias/libretro/mouse.h
native/x68000_machine/base74/alias/m68000/musashi/m68k.h
native/x68000_machine/base74/alias/x68k/x68kmemory.h native/x68000_machine/base74/alias/x68kmemory.h
native/x68000_machine/base74/audio_mix.c native/x68000_machine/base74/bridge.c
native/x68000_machine/base74/config.c native/x68000_machine/base74/cpu_bus.c
native/x68000_machine/base74/fileio.c native/x68000_machine/base74/host_draw.c
native/x68000_machine/base74/m68000/m68000.h native/x68000_machine/base74/mercury_absent.c
native/x68000_machine/base74/musashi/m68kconf.h native/x68000_machine/base74/x11/common.h
native/x68000_machine/base74/x11/dosio.h native/x68000_machine/base74/x11/dswin.h
native/x68000_machine/base74/x11/fileio.h native/x68000_machine/base74/x11/joystick.h
native/x68000_machine/base74/x11/juliet.h native/x68000_machine/base74/x11/keyboard.h
native/x68000_machine/base74/x11/mmsystem.h native/x68000_machine/base74/x11/mouse.h
native/x68000_machine/base74/x11/prop.h native/x68000_machine/base74/x11/status.h
native/x68000_machine/base74/x11/timer.h native/x68000_machine/base74/x11/windows.h
native/x68000_machine/base74/x11/windraw.h native/x68000_machine/base74/x11/winui.h
native/x68000_machine/base74/x11/winx68k.h native/x68000_machine/colour.h native/x68000_machine/glue.h native/x68000_machine/glue_line.h
native/x68000_machine/input.c native/x68000_machine/libretro_api.c native/x68000_machine/machine.c
native/x68000_machine/provenance.json native/x68000_machine/PROVENANCE.md
native/x68000_machine/state/legacy_stub.c native/x68000_machine/state/rr_state.c
native/x68000_machine/state/rr_state.h native/x68000_machine/state/snapshot.c
native/x68000_reference/audio_checks.c native/x68000_reference/audio_checks.h
native/x68000_reference/check_compat.h native/x68000_reference/CMakeLists.txt
native/x68000_reference/disk_checks.c native/x68000_reference/disk_checks.h
native/x68000_reference/hardware_clock.c native/x68000_reference/hardware_clock.h
native/x68000_reference/loading.h
native/x68000_reference/media_session.c native/x68000_reference/media_session.h native/x68000_reference/mouse_games.json native/x68000_reference/pad_keys.json native/x68000_reference/key_places.h
native/x68000_reference/payload.c native/x68000_reference/payload.h
native/x68000_reference/probe.c
native/x68000_reference/probe.h native/x68000_reference/reference_host.c
native/x68000_reference/rtc_clock_shim.h
native/x68000_reference/session_checks.c native/x68000_reference/session_checks.h
native/x68000_reference/state_store.c native/x68000_reference/state_store.h
native/x68000_reference/state_store_test.c native/x68000_reference/timing_checks.c
native/x68000_reference/timing_checks.h native/x68000_reference/video_checks.c
native/x68000_reference/video_checks.h native/x68000_native/CMakeLists.txt
native/x68000_native/decode.c native/x68000_native/guard_checks.c native/x68000_native/observe.c
native/x68000_native/observe.h tools/x68000_native.py tools/x68000_reference.py
tools/x68000_reference_check.py tools/x68000_base74.py tools/x68000_state_hardware.py tools/x68000_play_route.py tools/x68000_play_routes.py tools/x68000_saves_check.py tools/x68000_mouse_survey.py tools/x68000_disk_rewrite.py tests/test_x68000_disk_rewrite.py
retrorecomp/x68000_scan.py retrorecomp/x68000_program.py
retrorecomp/m68k_observed.py retrorecomp/m68k_media_knowledge.py retrorecomp/path_records.py retrorecomp/m68020_lengths.py tests/test_m68020_lengths.py retrorecomp/m68k_record_walk.py tests/test_m68k_observed.py tests/test_m68k_media_knowledge.py tests/test_m68k_record_walk.py retrorecomp/x68_knowledge.py tests/test_x68_knowledge.py tests/x68_generator_pins.json tests/test_schema3_modules.py
retrorecomp/systems/amiga.py retrorecomp/amiga.py retrorecomp/amiga_lha.py retrorecomp/amiga_media.py retrorecomp/amiga_hdf.py retrorecomp/amiga_whdload.py retrorecomp/amiga_edition.py
retrorecomp/amiga_codegen.py retrorecomp/amiga_translate.py retrorecomp/amiga_conversion.py retrorecomp/amiga_kickstart.py retrorecomp/amiga_knowledge.py retrorecomp/a1200_knowledge.py retrorecomp/amiga_vamiga.py retrorecomp/amiga_vamiga_display.py retrorecomp/amiga_vamiga_ports.py retrorecomp/amiga_vamiga_session.py docs/AMIGA.md tests/test_amiga_knowledge.py tests/amiga_generator_pins.json
native/amiga_whdload/rr_resload.c native/amiga_whdload/rr_resload.h native/amiga_whdload/rr_decrunch.c native/amiga_whdload/rr_decrunch.h
native/amiga_machine/CMakeLists.txt native/amiga_machine/amiga_session.h native/amiga_machine/amiga_session.cpp
native/amiga_machine/amiga_player.c native/amiga_machine/moira_map.cpp native/hostkit/adapters/rrhk_amiga.inc licenses/vamiga.md
tests/amiga_menu_harness.c tests/test_amiga_codegen.py tests/test_amiga_translate.py tests/test_amiga_vamiga_display.py tests/test_amiga_kickstart.py tests/test_amiga_lha.py tests/test_amiga_hdf_editions.py tests/test_amiga_media.py tests/test_amiga_hdf.py tests/test_git_steps.py tests/test_bridge_stdin.py tests/test_amiga_profile.py tests/test_amiga_resload.py tests/test_amiga_routes.py tests/test_amiga_whdload.py tests/test_editions.py
tests/amiga_resload_harness.c tests/test_observed_index_contract.py
retrorecomp/systems/atari_st.py retrorecomp/atarist.py retrorecomp/atarist_tos.py retrorecomp/atarist_disk.py retrorecomp/atarist_emutos.py retrorecomp/atarist_hatari.py retrorecomp/atarist_hatari_rollback.py retrorecomp/atarist_codegen.py retrorecomp/atarist_conversion.py retrorecomp/atarist_notes.py retrorecomp/atarist_knowledge.py docs/ATARI_ST.md
native/atarist_machine/CMakeLists.txt native/atarist_machine/atarist_session.c native/atarist_machine/atarist_session.h native/atarist_machine/atarist_snapshot.h
native/atarist_machine/atarist_player.c native/atarist_machine/libretro/libretro.h native/hostkit/adapters/rrhk_atarist.inc licenses/hatari.md licenses/emutos.md licenses/m68k-recomp-core-atari-st-permission.md
tests/test_atarist_profile.py tests/test_atarist_codegen.py tests/test_atarist_disk.py tests/test_atarist_ipf_platform.py tests/test_atarist_notes.py tests/test_atarist_knowledge.py tests/atarist_generator_pins.json tests/test_atarist_timer_d.py
native/atarist_machine/atarist_vector_checks.c tools/atarist_vector_selftest.py tests/test_atarist_vectors.py
native/amiga_machine/amiga_vector_checks.cpp tools/amiga_vector_selftest.py native/amiga_machine/m68020_vector_checks.cpp tools/amiga_m68020_vectors.py tests/test_amiga_vectors.py tools/amiga_saves_check.py native/amiga_machine/amiga_blit_checks.cpp tools/amiga_blitter_selftest.py tests/test_amiga_blitter.py native/amiga_machine/amiga_display_checks.cpp native/amiga_machine/amiga_rollback_checks.cpp tools/amiga_rollback_selftest.py tests/test_amiga_rollback.py native/amiga_machine/amiga_cd32_pad_checks.cpp tools/amiga_cd32_pad_selftest.py tests/test_amiga_cd32_pad.py native/amiga_machine/amiga_bus.h native/amiga_machine/amiga_bus.cpp tools/amiga_display_selftest.py tests/test_amiga_display.py retrorecomp/computer_routes.py tests/test_computer_routes.py tools/amiga_route_captures.py
native/amiga_machine/amiga_savefile.h
native/atarist_machine/atarist_hardware_checks.c tools/atarist_hardware_check.py tools/atarist_hardware_asm.py tests/test_atarist_hardware.py
native/atarist_machine/atarist_snapshot_checks.c tools/atarist_snapshot_check.py tests/test_atarist_snapshot.py
tools/atarist_saves_check.py tests/test_atarist_saves.py tools/atarist_keys_check.py tests/test_atarist_keys_check.py tools/atarist_prefetch_check.py tools/atarist_sweep_guard_check.py tools/atarist_saves_game.py
native/msx_machine/msx_machine.h native/msx_machine/msx_machine.c native/msx_machine/msx_reference_main.c tools/msx_reference.py tests/test_msx_reference.py
native/tms9918/tms9918.c native/tms9918/tms9918.h native/ay38910/ay38910.c native/ay38910/ay38910.h native/msx_machine/msx_psg.c native/msx_machine/msx_hardware_checks.c native/msx_machine/msx_cart.c retrorecomp/msx_rom.py retrorecomp/msx_disk.py retrorecomp/msx_knowledge.py retrorecomp/msx2plus_knowledge.py tests/test_msx_knowledge.py native/msx_machine/msx_music.c native/msx_machine/msx_music.h native/msx_machine/msx_opll_state.inc native/msx_machine/emu2413/LICENSE native/msx_machine/emu2413/emu2413.c native/msx_machine/emu2413/emu2413.h native/msx_machine/emu2413/revision.json tests/test_msx_music.py tests/test_msx_rom.py tools/msx_first_read.py
native/msx_machine/msx_native_main.c tools/msx_native.py tools/msx_route_captures.py tools/msx_panel.py tools/msx_write_disk.py tools/msx_fm_cart.py tools/msx_kanji_cart.py native/media_request.h tools/msx_fdc_selftest.py native/msx_machine/msx_fdc_checks.c tests/test_msx_fdc.py tools/msx_drive_state_selftest.py native/msx_machine/msx_drive_state_checks.c tests/test_msx_drive_state.py tests/test_msx_native.py
retrorecomp/systems/zx_spectrum.py retrorecomp/zxs_snapshot.py retrorecomp/zxs_roms.py retrorecomp/zxs_conversion.py retrorecomp/zxs_tape.py retrorecomp/zxs_tzx.py
licenses/zx-spectrum-roms.md docs/ZX_SPECTRUM.md tests/test_zx_spectrum.py
retrorecomp/zxs_build.py native/zxs_machine/zxs_machine.c native/zxs_machine/zxs_machine.h native/zxs_machine/zxs_machine_checks.c tools/zxs_machine_selftest.py
native/zxs_machine/zxs_player.c native/hostkit/adapters/rrhk_zxs.inc native/zxs_machine/zxs_glue.inc native/zxs_machine/zxs_headless.inc
native/zxs_machine/zxs_cpu_start.inc native/zxs_machine/zxs_native_main.c native/zxs_machine/zxs_reference_main.c native/zxs_machine/zxs_tape.inc retrorecomp/zxs_routes.py retrorecomp/zxs_starts.py tools/zxs_native.py tools/zxs_tape_selftest.py
retrorecomp/systems/msx.py retrorecomp/msx_cbios.py retrorecomp/msx_build.py retrorecomp/msx_conversion.py retrorecomp/msx_routes.py licenses/cbios.md docs/MSX.md
native/msx_machine/msx_glue.inc native/msx_machine/msx_player.c native/hostkit/adapters/rrhk_msx.inc native/tms9918/tms_tiles.inc
native/msx_machine/msx_v9938.c native/msx_machine/msx_v9938_draw.c native/msx_machine/msx_v9938_cmd.c native/msx_machine/msx_msx2.c
native/msx_machine/msx2_checks_regs.c native/msx_machine/msx2_checks_modes.c native/msx_machine/msx2_checks_sprites.c native/msx_machine/msx2_checks_board.c
native/msx_machine/msx2_checks_cmd_bytes.c native/msx_machine/msx2_checks_cmd_dots.c native/msx_machine/msx2_checks_cmd_line.c native/msx_machine/msx_route.inc native/msx_machine/msx_headless.inc native/msx_machine/msx_state.c native/msx_machine/msx_sram.c native/msx_machine/msx_sram.h native/msx_machine/msx_fdc.c native/msx_machine/msx_fdc.h native/msx_machine/msx_state_file.inc native/msx_machine/msx_snapshot.inc native/msx_machine/msx2_checks_state.c native/msx_machine/msx2plus_checks.c native/msx_machine/msx_music_checks.c
native/audio_box.h native/audio_box_checks.c tools/audio_box_selftest.py tests/test_audio_box.py
native/z80_chain_state.inc native/state_file.h native/state_file_checks.c tools/z80_chain_state_selftest.py tests/test_z80_chain_state.py
native/disk_copies.inc native/disk_copies_checks.c tools/disk_copies_selftest.py tests/test_disk_copies.py
retrorecomp/systems/amstrad_cpc.py retrorecomp/cpc_disk.py retrorecomp/cpc_firmware.py docs/AMSTRAD_CPC.md tools/cpc_panel.py
retrorecomp/systems/amstrad_cpc.py retrorecomp/cpc_build.py retrorecomp/cpc_disk.py retrorecomp/cpc_firmware.py tests/test_cpc_build.py docs/AMSTRAD_CPC.md tools/cpc_panel.py
retrorecomp/systems/amstrad_cpc.py native/cpc_machine/cpc_reference_main.c tools/cpc_reference.py tests/test_cpc_reference.py native/cpc_machine/cpc_native_main.c native/cpc_machine/cpc_headless.inc native/cpc_machine/cpc_player.c native/cpc_machine/cpc_state_file.inc native/cpc_machine/cpc_boot_input.h retrorecomp/cpc_conversion.py retrorecomp/cpc_roms.py retrorecomp/cpc_routes.py tests/test_cpc_routes.py licenses/amstrad-cpc-roms.md retrorecomp/state_envelope.py tests/test_cpc_conversion.py tests/test_cpc_roms.py tools/cpc_native.py tests/test_cpc_native.py
native/hostkit/adapters/rrhk_boot_keys.h native/hostkit/adapters/rrhk_cpc_keys.h native/hostkit/adapters/rrhk_cpc.inc retrorecomp/cpc_keys.py tests/test_cpc_keys.py
retrorecomp/cpc_build.py retrorecomp/cpc_disk.py retrorecomp/cpc_firmware.py tests/test_cpc_build.py docs/AMSTRAD_CPC.md tools/cpc_panel.py
native/cpc_machine/cpc_bus.h native/cpc_machine/cpc_crtc.c native/cpc_machine/cpc_crtc.h native/cpc_machine/cpc_gate_array.c native/cpc_machine/cpc_gate_array.h
native/cpc_machine/cpc_ppi.c native/cpc_machine/cpc_ppi.h native/cpc_machine/cpc_machine.c native/cpc_machine/cpc_machine.h native/cpc_machine/cpc_state.c native/cpc_machine/cpc_state.h native/cpc_machine/cpc_glue.inc native/cpc_machine/cpc_hardware_checks.c tools/cpc_hardware_selftest.py
native/upd765/dsk_image.c native/upd765/dsk_image.h native/upd765/upd765.c native/upd765/upd765.h native/upd765/upd765_checks.c
tools/upd765_selftest.py retrorecomp/cpc_timing.py tools/cpc_timing_table.py tests/test_cpc_timing.py tests/test_cpc_disk.py tests/test_cpc_hardware.py tests/test_cpc_profile.py
retrorecomp/systems/n64.py retrorecomp/n64.py retrorecomp/n64_core.py retrorecomp/n64_native.py retrorecomp/n64_conversion.py docs/NINTENDO_64.md
native/n64_machine/CMakeLists.txt native/n64_machine/n64_cpu.c native/n64_machine/n64_cpu.h native/n64_machine/n64_player.c
native/n64_machine/n64_session.cpp native/n64_machine/n64_session.h native/libretro_vulkan_host.c native/libretro_vulkan_host.h native/n64_machine/n64_stubs.c
native/n64_machine/glue/parallel_glue.cpp native/n64_machine/glue/parallel.h native/n64_machine/glue/libretro_private.h
native/n64_machine/glue/libretro_memory.h native/n64_machine/glue/osal_export.h native/n64_machine/glue/GLideN64_libretro.h
native/hostkit/adapters/rrhk_n64.inc licenses/mupen64plus-next.md tests/test_n64_profile.py tests/test_n64_native.py tools/n64_saves_check.py tools/n64_cpu_tests.py
tools/n64_sticks_selftest.py tools/n64_sticks/checks.c tests/test_n64_sticks.py tests/test_vulkan_picture.py
tests/test_c64_core_stage.py tests/test_c64_disk.py tests/test_c64_firmware.py tests/test_c64_routes.py tests/test_c64_profile.py tools/c64_core/CMakeLists.txt tools/c64_core/build.py
tools/c64_core/gate.cpp tools/c64_core/gate.py tools/c64_core/loop.py tools/c64_cpu_selftest.py tools/c64_cpu/peddle_bench.cpp tools/c64_cpu/stub/SubComponent.h tools/c64_cpu/shapes_test.cpp
tests/test_c64_cpu_forms.py
retrorecomp/c64_core.py retrorecomp/c64_cpu_forms.py retrorecomp/c64_shapes.py retrorecomp/c64_build.py retrorecomp/c64_conversion.py retrorecomp/c64_disk.py retrorecomp/c64_firmware.py
retrorecomp/c64_routes.py retrorecomp/systems/commodore_64.py licenses/virtualc64.md docs/COMMODORE_64.md
native/c64_machine/CMakeLists.txt native/c64_machine/c64_player.c native/c64_machine/c64_session.cpp native/c64_machine/c64_session.h
native/c64_machine/core/CMakeLists.txt native/c64_machine/core/core_files.txt native/c64_machine/core/folders.cmake
native/c64_machine/core/stubs/RemoteManager.h native/c64_machine/core/stubs/RetroShell.h native/hostkit/adapters/rrhk_c64.inc
tools/x68000_fixtures.py tools/x68000_fixture_disk.py tools/x68000_programs.py
tools/x68000_hardware_check.py tools/x68000_native_check.py tools/x68000_session_check.py
tests/test_x68000_conversion.py tests/test_x68000_fixture_disk.py tests/test_x68000_fixtures.py
tests/test_x68000_media.py tests/test_x68000_media_formats.py tests/test_x68000_native.py tests/test_x68000_native_check.py
tests/test_x68000_program.py tests/test_x68000_programs.py tests/test_x68000_reference.py
tests/test_x68000_reference_check.py tests/test_x68000_state.py tests/test_x68000_controls.py
tests/x68000_controls_harness.c tests/x68000_menu_harness.c tests/test_x68000_liveness.py tests/test_x68000_payload.py tests/x68000_payload_harness.c
tests/test_x68000_picture_line.py tests/test_x68000_play_routes.py tests/x68000_picture_line_harness.c tests/test_x68000_dmac.py tests/test_x68000_sprite_dirty.py tests/x68000_base_harness.py tests/x68000_dmac_harness.c tests/x68000_sprite_dirty_harness.c tests/test_x68000_redraw_marks.py tests/x68000_redraw_marks_harness.c tests/test_x68000_text_line.py tests/x68000_text_line_harness.c tests/test_x68000_adpcm.py tests/x68000_adpcm_harness.c tests/test_x68000_keyboard.py tests/x68000_keyboard_harness.c
native/autofire.h tools/autofire_selftest.py tests/test_autofire.py tools/start_select_selftest.py
native/game_options.h native/audio_filter.h native/audio_cushion.h
native/player_gamepad.c retrorecomp/player_gamepad.py tools/build_player_gamepad.py
tools/player_gamepad/CMakeLists.txt tools/player_gamepad/converter_pads.c
native/game_options_checks.c tools/game_options_selftest.py tests/test_player_gamepad.py
tools/package_installers.py tools/installers/windows.iss tools/installers/deb_launcher.sh
tools/installers/linux_install.sh tools/installers/linux_uninstall.sh
tests/test_installers.py docs/INSTALLING.md
retrorecomp/compiled_games.py retrorecomp/game_removal.py tests/test_game_removal.py tests/test_reportless_games.py
retrorecomp/compatibility.py assets/release-stamps.json tools/release_stamps.py tests/test_compatibility.py
retrorecomp/game_details.py retrorecomp/game_metadata.py retrorecomp/rom_sources.py retrorecomp/rom_from_export.py retrorecomp/recovered.py tests/test_rom_from_export.py tests/test_needs_original.py
retrorecomp/disc_unpack.py native/disc_pack_unpack.c
retrorecomp/romset_from_export.py retrorecomp/neogeo_unprepare.py native/neogeo_unprepare.c native/neogeo_unprepare_checks.c tools/neogeo_unprepare_selftest.py retrorecomp/zxs_from_export.py retrorecomp/kept_original.py
retrorecomp/taken_keys.py retrorecomp/take_back_marks.py retrorecomp/firmware_back.py
tests/test_take_back_safety.py tests/test_firmware_back.py
tests/test_romset_from_export.py
tests/test_game_cards.py tests/test_disk_sets.py tests/test_auto_detection.py tests/test_bulk_detection.py tests/test_x68000_identification.py tests/test_firmware_not_games.py
docs/COMPILED_GAMES.md docs/UPGRADES.md docs/UPGRADES_HISTORY.md docs/UPGRADES_HISTORY_OLDER.md
docs/AGENT_TEAM.md
tools/qualification_gauges.py tests/test_qualification_gauges.py
tools/compare_cover_matching.py
tools/test_rom_results.py tests/test_test_rom_results.py
tests/test_compiled_games.py
tests/test_queue_known.py tests/test_library_caches.py
retrorecomp/report_folders.py tests/test_report_folders.py tests/test_big_library.py tests/test_queue_saved.py tests/test_queue_solid.py tests/test_reading_revision.py tests/reading_pins.json
retrorecomp/credits_music.py
tools/credits_audio/CMakeLists.txt tools/credits_audio/player.c tools/build_credits_audio.py
tests/test_credits.py tools/credits_selftest.py
assets/credits/NOTICE.md docs/CREDITS.md
MEDIAS/trackers_chiploom/night_vector.mod
MEDIAS/trackers_chiploom/Pixel_Rush.mod
MEDIAS/trackers_chiploom/pocket_signals_v2.mod
retrorecomp/platforms.py retrorecomp/toolchain.py native/platform_io.h native/platform_io.c
retrorecomp/linux_desktop.py tests/test_linux_desktop.py
retrorecomp/languages.py
tools/build_languages.py tests/test_languages.py
retrorecomp/resources.py native/embedded_resources.h
docs/LANGUAGES.md
docs/QUALITY_REVIEW.md
native/language_checks.c tools/language_selftest.py native/hostkit/words/amiga.inc native/hostkit/words/c64.inc native/hostkit/words/cdi.inc native/hostkit/words/coleco.inc native/hostkit/words/cpc.inc native/hostkit/words/msx.inc native/hostkit/words/psx.inc
native/runtime_i18n.h native/runtime_catalog.inc
assets/locales/fr.json assets/locales/it.json assets/locales/es.json assets/locales/de.json
assets/locales/zh.json assets/locales/ja.json assets/locales/ru.json
assets/board-trophy.png assets/board-gem-gold.png assets/board-gem-platinum.png assets/board-gem-diamond.png
assets/discord-symbol-white.png
assets/RetroRecomp-UI-JP.otf assets/RetroRecomp-UI-SC.otf assets/font-coverage.json licenses/Noto.md
assets/RetroRecomp-Mono.ttf licenses/ShareTechMono.md
native/paths_posix.inc native/learning_posix.c native/font6x10.h native/font10x20.h
native/platform_posix_checks.c tools/linux_sms_selftest.py
retrorecomp/freshness.py retrorecomp/compilation_inputs.py retrorecomp/stamp_inputs.py retrorecomp/stamp_exclusions.py tests/test_stamp_inputs.py tests/test_stamp_isolation.py tests/test_stamp_growth.py tests/test_published_stamps.py tests/stamp_moves.json tests/published_sets.json tests/test_legacy_request_shape.py tests/test_compilation_inputs.py tools/std_baseline.py tests/test_std_baseline.py tests/test_system_profiles.py
retrorecomp/snes_knowledge.py tests/test_snes_knowledge.py
tests/test_build_budget.py
tests/test_compiler_durability.py
retrorecomp/queue_state.py tests/test_queue_state.py tests/test_console_jobs.py
retrorecomp/live_queue.py tests/test_live_queue.py
retrorecomp/run_priority.py tests/test_run_priority.py retrorecomp/conversion_pause.py tests/test_conversion_pause.py
retrorecomp/cover_apply.py retrorecomp/cover_start.py tests/test_cover_apply.py
retrorecomp/game_titles.py tests/test_game_titles.py
retrorecomp/game_names.py tests/test_game_names.py retrorecomp/gamelist_xml.py tests/test_gamelist_xml.py
tests/test_freshness.py
tests/test_stop_now.py
retrorecomp/feedback.py native/runtime_feedback.c native/runtime_feedback.h native/runtime_feedback_sdl.h
tools/runtime_feedback_selftest.py native/runtime_feedback_checks.c tests/test_feedback.py
tools/gameplay_feedback_selftest.py
.gitattributes .gitignore .github/workflows/checks.yml .github/ISSUE_TEMPLATE/config.yml
tools/build_site.py tests/test_site.py
site/index.html site/styles.css site/404.html
README.md LICENSE CONTRIBUTING.md AGENTS.md CLAUDE.md THIRD_PARTY_NOTICES.md
RetroRecomp.py requirements.txt
docs/ARCHITECTURE.md docs/STANDARDS.md docs/AGENTS_GUIDE.md docs/HOST_KIT.md docs/QUALIFICATION.md docs/NEW_MACHINE.md
tests/test_machine_registry.py docs/BUILDING.md docs/COMPATIBILITY.md docs/KNOWN_FAILURES.md docs/FAQ.md docs/BOXART.md docs/AUDIO.md
docs/RUNTIME_FEEDBACK.md
docs/INDEX.md tools/check_doc_links.py tools/status_lint.py tests/test_doc_links.py tests/test_status_lint.py
docs/UPSTREAMS.md retrorecomp/upstreams.py tools/check_upstreams.py tests/test_upstreams.py
docs/CONTROLS.md docs/MULTIPLAYER.md docs/ROADMAP.md docs/RELEASE_NOTES.md docs/SYSTEM_PROFILES.md docs/GAME_GEAR.md docs/GAME_BOY.md docs/NES.md
docs/MASTER_SYSTEM.md docs/MEGADRIVE.md docs/CPU_68000.md docs/CPU_Z80.md docs/CPU_6502.md docs/CPU_SM83.md docs/CPU_65816_SPC700.md docs/CPU_SH2.md
docs/NES_LOG.md docs/GAME_BOY_LOG.md docs/NEOGEO_LOG.md docs/SNES_LOG.md docs/MEGADRIVE_LOG.md docs/CPS1_LOG.md docs/SCREENSHOTS.md
MEDIAS/RetroRecomp_logo.png MEDIAS/RetroRecomp_logo_black.png MEDIAS/RetroRecomp_ban.png
MEDIAS/RetroRecomp_logo_outlined.png MEDIAS/RetroRecomp_cartridge_rr.png MEDIAS/RetroRecomp_header_dark.png MEDIAS/RetroRecomp_header_light.png MEDIAS/RetroRecomp_consoles.png
MEDIAS/RetroRecomp_Master_System_Collection.png
MEDIAS/RetroRecomp_Converter_en.png MEDIAS/RetroRecomp_Collection_en.png MEDIAS/RetroRecomp_FrontEnd_fr.jpg MEDIAS/RetroRecomp_Multiplayer_en.png MEDIAS/RetroRecomp_Multiplayer_ja.png
MEDIAS/RetroRecomp_Help_it.png MEDIAS/RetroRecomp_Leaderboard_fr.png
MEDIAS/RetroRecomp_FrontEnd_TV_ru.jpg MEDIAS/RetroRecomp_FrontEnd_Wheel_de.jpg MEDIAS/RetroRecomp_Options_ja.png MEDIAS/RetroRecomp_Options_ru.png MEDIAS/RetroRecomp_Credits_zh.png MEDIAS/RetroRecomp_F2_Menu_en.png MEDIAS/RetroRecomp_Looks.jpg MEDIAS/RetroRecomp_Video_Explainer.jpg MEDIAS/RetroRecomp_Video_Architecture.jpg MEDIAS/RetroRecomp_Video_Multiplayer.jpg MEDIAS/RetroRecomp_Resume_en.png MEDIAS/RetroRecomp_Saves_en.png MEDIAS/RetroRecomp_RomFolders_en.png
MEDIAS/RetroRecomp_learning_cycle.png
MEDIAS/TAG_SHOOTING.png assets/tag-shooting.png
profiles/example.sms.toml
assets/Retro-Recomp-banner.png assets/Retro-Recomp-mark.png assets/Retro-Recomp.ico
assets/Retro-Recomp-consoles.png assets/Retro-Recomp-cartridge.png
assets/Retro-Recomp-icon-16.png assets/Retro-Recomp-icon-20.png
assets/Retro-Recomp-icon-24.png assets/Retro-Recomp-icon-32.png
assets/Retro-Recomp-icon-40.png assets/Retro-Recomp-icon-48.png
assets/Retro-Recomp-icon-64.png assets/Retro-Recomp-icon-128.png
assets/Retro-Recomp-icon-256.png assets/Retro-Recomp-cartridge-256.png assets/Retro-Recomp-cartridge.ico
assets/tools/upx.exe assets/tools/upx-amd64_linux
licenses/z80-recomp-core.md licenses/smsggrecomp.md licenses/misc-fixed.md retrorecomp/notices.py tests/test_game_notices.py licenses/superzazu-z80.md licenses/SDL2.md licenses/xbr.md licenses/crt-lottes.md
licenses/gb-recompiled.md licenses/dear-imgui.md licenses/nesrecomp.md licenses/emu2413.md
licenses/UPX.md licenses/llvm-mingw.md
licenses/segagenesisrecomp.md licenses/snesrecomp.md
licenses/geolith.md licenses/lithogen.md licenses/musashi.md
licenses/x68000-machine.md licenses/fmgen.md
licenses/upx-5.3.0-src.tar.xz
licenses/SingleStepTests-z80.md licenses/SingleStepTests-sm83.md licenses/SingleStepTests-huc6280.md licenses/SingleStepTests-m68000.md licenses/Python.md
licenses/Pillow.md licenses/PyInstaller.md licenses/PyInstaller-hooks.md
licenses/OpenSSL.md licenses/zlib.md licenses/zlib-ng.md licenses/cryptography.md
retrorecomp/__init__.py retrorecomp/imported_store.py retrorecomp/artwork.py retrorecomp/batch.py retrorecomp/editions.py
retrorecomp/build_cleanup.py tests/test_build_cleanup.py
retrorecomp/cover_settings.py retrorecomp/cover_sources.py tests/test_cover_sources.py
retrorecomp/cover_titles.py tests/test_cover_titles.py
retrorecomp/machine_icons.py retrorecomp/machine_icon_pins.py tests/test_machine_icons.py tools/prepare_logo.py tests/test_logo.py
retrorecomp/export_identity.py tests/test_export_identity.py
retrorecomp/cover_references.py assets/cover-references.json tests/test_cover_references.py
retrorecomp/core.py retrorecomp/sega8_conversion.py retrorecomp/conversion_common.py retrorecomp/conversion_gates.py retrorecomp/delivery_evidence.py retrorecomp/sega_dumps.py tests/test_sega_dumps.py retrorecomp/sega_evidence.py retrorecomp/cpu.py retrorecomp/z80_chain.py tests/test_z80_chain.py
tests/test_conversion_common.py tests/test_conversion_gates.py tests/test_delivery_evidence.py tests/test_packed_fallback.py tests/test_x68000_common.py tests/x68000_common_golden.json tests/conversion_gates_golden.json tests/test_path_tables_snapshot.py tests/conversion_common_golden.json tools/ab_conversion.py tests/test_ab_conversion_guard.py tools/startup_cost.py tests/test_startup_cost.py tools/gba_frame_cost.py tests/test_gba_frame_cost.py tests/test_sdl_install.py tests/test_dependency_pins.py tests/test_pinned_checkout_move.py
retrorecomp/format_routing.py tests/test_formats.py
retrorecomp/queue_import.py retrorecomp/conversion_run.py retrorecomp/shared_run.py retrorecomp/throttle.py tests/test_throttle.py retrorecomp/ui_bridge.py retrorecomp/ui_bridge_options.py retrorecomp/ui_bridge_games.py retrorecomp/box_art_cache.py retrorecomp/options_service.py retrorecomp/reconvert_run.py retrorecomp/cover_requests.py retrorecomp/ui_bridge_online.py retrorecomp/ui_bridge_front_end.py retrorecomp/board_data.py retrorecomp/ui_bridge_multiplayer.py retrorecomp/ui_bridge_nearby.py retrorecomp/multiplayer_services.py tests/test_ui_bridge.py
gui/Cargo.toml gui/Cargo.lock retrorecomp/ui_bridge_extras.py retrorecomp/window.py licenses/Rust-window.md tools/build_window_notices.py tests/test_window_notices.py tests/test_cover_removal.py retrorecomp/branding.py gui/src/credits.rs gui/src/extras.rs gui/src/extras_app.rs gui/src/earlier.rs gui/src/help.rs gui/src/account.rs gui/src/account_app.rs gui/src/app.rs gui/src/band.rs gui/src/band_motion.rs gui/src/board.rs gui/src/bridge.rs gui/src/columns.rs gui/src/covers.rs gui/src/cover_cache.rs gui/src/display.rs gui/src/form.rs gui/src/games.rs gui/src/games_app.rs gui/src/gfx.rs gui/src/i18n.rs gui/src/icons.rs gui/src/json.rs gui/src/kern.rs gui/src/local.rs gui/src/logview.rs gui/src/looks.rs gui/src/name_looks.rs gui/src/names_app.rs gui/src/main.rs gui/src/memory.rs gui/src/model.rs gui/src/mp.rs gui/src/mp_app.rs gui/src/mp_draw.rs gui/src/mp_lobby.rs gui/src/grip.rs gui/src/mp_pane.rs gui/src/mp_pane_app.rs gui/src/match_rig.rs tools/window_match_check.py gui/src/options.rs gui/src/options_app.rs gui/src/overlay.rs gui/src/paint.rs gui/src/pictures.rs gui/src/png.rs gui/src/preview.rs gui/src/process.rs gui/src/progress.rs gui/src/prompt.rs gui/src/raster.rs gui/src/roms.rs gui/src/runtime.rs tools/runtime_payload.py tests/test_runtime_payload.py gui/src/native_pick.rs gui/src/sheet.rs gui/src/strip.rs gui/src/text.rs gui/src/theme.rs gui/src/view.rs gui/src/wall.rs gui/src/wall_app.rs gui/src/wall_decode.rs gui/src/wall_draw.rs gui/src/wall_input.rs gui/src/welcome.rs gui/src/wheel_pick.rs
retrorecomp/gui_common.py
retrorecomp/console_menu.py
retrorecomp/native_dialog.py tests/test_native_dialog.py
tests/test_leaderboard.py
retrorecomp/time_estimates.py assets/conversion-times.json tools/conversion_times.py tests/test_time_estimates.py
retrorecomp/firmware_search.py tests/test_firmware_search.py
retrorecomp/firmware_held.py tests/test_firmware_held.py
retrorecomp/rom_folder_map.py retrorecomp/ui_bridge_roms.py retrorecomp/ui_bridge_earlier.py retrorecomp/earlier_exports.py tests/test_earlier_exports.py retrorecomp/firmware_store.py assets/rom-folders.json tests/test_rom_folders.py
retrorecomp/bios_tree.py tests/test_bios_tree.py
tests/test_gui_covers.py
retrorecomp/front_end.py retrorecomp/front_end_common.py tests/test_front_end.py
tests/pinned_sources.py tests/test_data_directory_guard.py
retrorecomp/game_logs.py tests/test_game_logs.py tests/test_log_english.py retrorecomp/game_profiles.py retrorecomp/device_settings.py tests/test_device_settings.py tests/test_gun_declarations.py tests/test_game_profiles.py
retrorecomp/cli_support.py retrorecomp/cli_commands.py retrorecomp/cli_doctor.py retrorecomp/base_sync.py tests/test_cli.py docs/COMMAND_LINE.md docs/FORMATS.md
retrorecomp/announcement.py tests/test_announcement.py tests/test_hostkit_adapters.py tests/test_console_order.py tests/test_f1_lines.py tests/test_packaging_excludes.py tests/test_options_restart.py
retrorecomp/i18n.py retrorecomp/updater.py
retrorecomp/nes_build.py tests/test_nes_build.py
retrorecomp/library.py retrorecomp/knowledge.py tests/test_imported_store.py retrorecomp/paths.py retrorecomp/publishing.py retrorecomp/packing.py tests/test_packing.py tests/test_compress_option.py tests/test_console_menu.py
assets/compilation-knowledge.json.gz tools/build_compilation_knowledge.py tests/test_knowledge.py docs/COMPILATION_LIBRARY.md
tests/test_qualified_bank.py
retrorecomp/knowledge_build.py retrorecomp/knowledge_exchange.py retrorecomp/knowledge_document.py retrorecomp/knowledge_base_archive.py retrorecomp/kept_base.py tests/test_kept_base.py retrorecomp/base_download.py tests/test_base_download.py tests/test_knowledge_exchange.py
retrorecomp/path_profiles.py tests/test_paths_schema.py tests/test_paths_exchange.py
retrorecomp/online.py retrorecomp/online_link.py retrorecomp/online_account.py retrorecomp/online_board.py retrorecomp/online_sharing.py retrorecomp/online_base.py retrorecomp/online_reports.py retrorecomp/service_link.py retrorecomp/report_queue.py retrorecomp/reports_sent.py tests/test_reports_sent.py tests/test_report_queue.py tests/test_service_link.py retrorecomp/tls_roots.py tests/test_tls_roots.py retrorecomp/shared_batch.py tests/test_online.py tests/test_shared_sync.py retrorecomp/conversion_counts.py tests/test_conversion_counts.py tests/test_newer_exports.py
tests/test_problem_reports.py tests/test_gui_state.py tests/test_scan_levels_read.py tests/test_shop_display.py tests/test_conversion_rewards.py tests/test_offered_hints.py tests/test_sega_functions_gate.py tests/test_shared_base.py tests/test_base_store.py tests/test_shared_ng.py tests/test_internet_warning_option.py tests/test_show_tips_option.py tests/bridge_patching.py tests/test_front_end_guns.py tests/bridge_host.py tests/test_bridge_games.py tests/test_bridge_line.py tests/test_batch_start_fast.py tests/test_bridge_queue.py tests/test_bridge_reports.py tests/test_bridge_multiplayer.py tests/test_bridge_updates.py tests/test_bridge_work.py
retrorecomp/gameboy_host.py
retrorecomp/report_schema.py tests/test_report_schema.py tests/test_report_writers.py
retrorecomp/timings.py tests/test_timings.py
retrorecomp/core_budget.py tests/test_core_budget.py retrorecomp/route_verdict.py tests/test_route_verdict.py
retrorecomp/object_store.py tests/test_object_store.py
retrorecomp/simulation_identity.py tests/test_simulation_identity.py tools/simulation_identity_selftest.py retrorecomp/special_controls.py tests/test_special_controls.py
retrorecomp/netplay_recipe.py tests/test_netplay_recipe.py tools/netplay_recipe_selftest.py
retrorecomp/netplay/__init__.py retrorecomp/netplay/session_pipe.py retrorecomp/netplay/session_game.py
retrorecomp/netplay/input_records.py retrorecomp/netplay/session_transport.py retrorecomp/netplay/link_simulator.py
retrorecomp/netplay/lockstep.py tests/test_netplay_lockstep.py tests/test_netplay_closing.py tools/netplay_lockstep_selftest.py tools/netplay_game_smoke.py
tools/netplay_lan_acceptance.py
retrorecomp/netplay/time_sync.py retrorecomp/netplay/worker_channel.py retrorecomp/netplay/worker.py
retrorecomp/netplay/worker_client.py retrorecomp/netplay/scripted_inputs.py tests/test_netplay_worker.py
retrorecomp/netplay/launch.py tests/test_netplay_security.py
retrorecomp/netplay/rollback.py tests/test_netplay_rollback.py tools/netplay_rollback_selftest.py tests/test_netplay_late_join.py tools/session_late_join_selftest.py
retrorecomp/netplay/late_join.py
retrorecomp/netplay/invitation.py retrorecomp/netplay/internet_key.py retrorecomp/netplay/reach.py retrorecomp/netplay/adapters.py retrorecomp/netplay/firewall_check.py retrorecomp/netplay/handshake.py retrorecomp/netplay/sealing.py retrorecomp/netplay/control.py
retrorecomp/netplay/datagram.py retrorecomp/netplay/limits.py retrorecomp/netplay/room_log.py
retrorecomp/netplay/lan_transport.py retrorecomp/netplay/lan_late.py retrorecomp/netplay/room_worker.py retrorecomp/netplay/room_cli.py retrorecomp/netplay/lag_link.py
tests/test_netplay_transport.py tests/test_netplay_loopback.py tests/test_netplay_internet_key.py tests/test_netplay_reach.py tests/test_netplay_ipv6.py tests/internet_key_1_15_6.py tests/test_netplay_protocol_numbers.py tests/test_netplay_adapters.py tests/test_netplay_firewall_check.py tests/test_netplay_keyboard_relaunch.py tests/test_netplay_guns.py tests/test_netplay_link.py tests/test_netplay_internet_room.py
retrorecomp/netplay/lobby.py retrorecomp/netplay/lobby_check.py retrorecomp/netplay/lobby_client.py
tests/test_netplay_lobby.py tests/test_netplay_lobby_loopback.py
retrorecomp/netplay/seat_map.py retrorecomp/netplay/gun_modes.py tests/test_netplay_seat_map.py
retrorecomp/netplay/nearby.py retrorecomp/netplay/nearby_transport.py tests/test_netplay_nearby.py tests/test_netplay_nearby_transport.py
retrorecomp/netplay/online_list.py retrorecomp/netplay/online_rooms.py retrorecomp/netplay/ping_probe.py retrorecomp/netplay/lan_online.py retrorecomp/netplay/dual_stack.py retrorecomp/netplay/ipv6_address.py retrorecomp/netplay/reach6.py retrorecomp/netplay/room_ipv6.py tests/online_fake_site.py tests/test_netplay_online_list.py tests/test_netplay_online_rooms.py tests/test_netplay_online_vectors.py tests/test_netplay_online_room.py tests/fixtures/m2_contract_vectors.json
retrorecomp/validation.py retrorecomp/windows.py
tests/test_popup_menu.py
native/snes_dsp1_projection.inc
native/snes_dsp1_vectors.h
tools/snes_hdma_selftest.py
retrorecomp/peripherals.py
retrorecomp/metadata.py tests/test_metadata.py
retrorecomp/systems/__init__.py retrorecomp/systems/master_system.py
retrorecomp/systems/registry.py retrorecomp/systems/specs.py retrorecomp/systems/hooks.py retrorecomp/systems/lookup.py tests/test_registration_surface.py
retrorecomp/systems/game_gear.py retrorecomp/systems/game_boy.py retrorecomp/systems/game_boy_color.py
retrorecomp/gameboy.py retrorecomp/gameboy_runtime.py
retrorecomp/gameboy_pgo.py tools/gameboy_pgo_profile.py tests/test_gameboy_pgo.py
retrorecomp/pgo_guard.py tools/pgo_common.py
native/gb_pgo_dmg.json native/gb_pgo_dmg.profdata native/gb_pgo_cgb.json native/gb_pgo_cgb.profdata
retrorecomp/gameboy_build.py retrorecomp/gameboy_boundary.py tests/test_gameboy_build.py
native/gb_boundary_checks.c tools/gameboy_boundary_selftest.py
retrorecomp/gameboy_hardware.py retrorecomp/gameboy_color_hardware.py retrorecomp/gbc_knowledge.py tests/test_gbc_knowledge.py
native/gb_audio_checks.c tools/gameboy_hardware_selftest.py
retrorecomp/gameboy_coverage.py tests/test_gameboy_coverage.py
retrorecomp/nes.py retrorecomp/nes_codegen.py retrorecomp/nes_refusal.py tests/test_nes_refusal.py retrorecomp/nes_runtime.py retrorecomp/nes_ram.py retrorecomp/nes_state_layout.py retrorecomp/nes_checks.py tests/test_nes_checks.py tools/nes_saves_check.py tools/nes_route_captures.py tools/nes_owner_trial.py tools/nes_cross_os.py tools/nes_state_prg_check.py retrorecomp/systems/nes.py tests/test_nes.py
tests/test_nes_ram.py tests/test_nes_state_layout.py tests/test_nes_optimization.py
native/CMakeLists.txt native/banked_cpu_checks.c native/banked_dispatch.c
native/banked_emitter.inc native/banked_runtime.inc native/banked_vectors.c native/banked_reference_state.inc
native/host_checks.c
native/sms_runtime.profdata native/sms_runtime.json
retrorecomp/sega8_pgo.py tools/sega8_pgo_profile.py tests/test_sega8_pgo.py
native/host_control.h native/icon.c native/icon.h native/icon_checks.c
native/input_checks.c native/launcher.c native/learning.c native/learning.h
native/manifest.inc native/paths.c native/paths.h
native/xbr_filter.h native/xbr_sdl.h native/xbr_checks.c tools/xbr_selftest.py
native/crt_look_checks.c tools/crt_look_selftest.py tests/test_crt_looks.py
tools/crt_shader_selftest.py tools/crt_shader_probe/probe.c
native/scale2x.h native/planar_rows.h native/stereo_fir.h
native/nes_sprite_shift.h native/nes_sprite_extra.inc
native/pixel_optimization_checks.c tools/pixel_optimization_selftest.py
tests/fixtures/presentation/mode4_reference.inc
docs/RUNTIME_PERFORMANCE.md
docs/PERFORMANCE.md
native/retro_menu.c native/retro_menu.h native/retro_keyboard.h
native/gb_ram_helpers.h native/gb_ram_checks.c tools/gameboy_ram_selftest.py
native/gb_tick_fast.h native/gb_tick_checks.c tools/gameboy_tick_selftest.py
native/gb_wisdom_checks.c tools/gameboy_wisdom_selftest.py
native/gb_frame_trace.h retrorecomp/gameboy_delivery.py tests/test_gameboy_delivery.py
tools/gameboy_saves_check.py tests/test_gameboy_saves_tool.py
tools/gameboy_states_check.py tests/test_gameboy_states_tool.py
retrorecomp/gameboy_cartridge.py tests/test_gameboy_cartridge.py
tools/fetch_sm83_vectors.py native/gb_sm83_vector_checks.c tools/gameboy_sm83_vector_selftest.py tests/test_gameboy_sm83_vectors.py
tools/fetch_huc6280_vectors.py native/pce_huc6280_vector_checks.cpp tools/pce_huc6280_vector_selftest.py tests/test_pce_huc6280_vectors.py
tools/pce_mame_compare.py tests/test_pce_mame_compare.py tools/pce_route_captures.py tests/test_pce_route_captures.py tests/test_pce_knowledge.py tests/test_pce_player_record.py
native/pce_huc6280_native_checks.cpp tools/pce_huc6280_native_vector_selftest.py tests/test_pce_huc6280_native_vectors.py
native/pce_snapshot_checks.cpp tools/pce_snapshot_selftest.py tools/pce_snapshot_rom.py tests/test_pce_snapshot.py
tools/gameboy_ei_check.py tests/test_gameboy_ei_delay.py
native/gb_state_compare.h native/gb_halt_checks.c tools/gameboy_halt_selftest.py tests/test_gameboy_halt_bound.py
native/wide_digest.h tools/wide_digest_selftest.py tests/test_wide_digest.py native/gb_ppu_object_span.h native/gb_ppu_span_checks.c native/gbc_hardware_checks.c tools/gameboy_color_selftest.py tests/test_gameboy_color.py tests/test_gameboy_color_hardware.py tools/gameboy_ppu_span_selftest.py tests/test_gameboy_perf.py native/gb_digest.h native/gb_machine_state.h native/gb_machine_checks.c tools/gameboy_machine_selftest.py tests/test_gameboy_machine_state.py
native/gb_link.h native/gb_link_checks.c native/gbc_link_checks.c tools/gameboy_link_selftest.py tools/gameboy_link_play.py tests/test_gameboy_link.py
tests/test_gameboy_helper_counts.py tests/test_gameboy_lyc_interrupt.py
tools/gameboy_campaign.py tools/gameboy_cross_os.py tests/test_gameboy_cross_os.py
tools/gameboy_testroms.py tests/test_gameboy_testroms.py tests/test_gameboy_unused_io.py tests/test_gameboy_ly_wait.py tests/test_gameboy_boot_apu.py
native/nes_dense_codegen.inc native/nes_live_codegen.inc native/nes_ram.inc
native/nes_audio_checks.c tools/nes_audio_selftest.py
native/nes_dense_checks.c tools/nes_native_selftest.py
native/nes_guarded_checks.c tools/nes_guarded_selftest.py
native/nes_windows_checks.c tools/nes_windows_selftest.py
native/retro_nes.h native/nes_machine_state.inc native/nes_mapper_state.inc native/nes_state.c
native/nes_machine_checks.c tools/nes_machine_selftest.py tools/nes_precision_checks.c tools/nes_precision_selftest.py tests/test_nes_precision.py
native/nes_ppu_fast.inc native/nes_ppu_lazy.inc native/nes_apu_batch.inc native/nes_ppu_checks.c tools/nes_ppu_selftest.py native/nes_mmc1_checks.c tools/nes_mmc1_selftest.py native/nes_ram_sweep_checks.c tools/nes_ram_sweep_selftest.py tools/nes_static_mapper_selftest.py
tools/nes_state_selftest.py
retrorecomp/nes_machine.py retrorecomp/nes_catalog.py retrorecomp/nes_optimization.py
retrorecomp/cartridge16.py retrorecomp/megadrive_rom.py retrorecomp/snes_rom.py retrorecomp/console16.py retrorecomp/megadrive.py retrorecomp/megadrive_codegen.py retrorecomp/megadrive_evidence.py retrorecomp/megadrive_bus_rules.py retrorecomp/megadrive_rules.py retrorecomp/systems/console16.py
retrorecomp/m68000.py native/m68000_state_helpers.h native/m68000_backend.h native/m68000_backend.c
native/m68000_backend_checks.c tools/m68000_backend_selftest.py
native/m68000_decode_rules_checks.c tools/m68000_decode_rules_selftest.py
retrorecomp/neogeo.py retrorecomp/neogeo_build.py retrorecomp/systems/neogeo.py
retrorecomp/neogeo_catalogue.py retrorecomp/neogeo_conversion.py retrorecomp/neogeo_enhanced_sound.py retrorecomp/neogeo_homebrew.py
retrorecomp/neogeo_state_checks.py retrorecomp/neogeo_knowledge.py
retrorecomp/neogeo_optimization.py
retrorecomp/neogeo_persistence_checks.py
tests/test_neogeo_enhanced_sound.py tests/test_neogeo_homebrew.py tests/test_neogeo_converter.py tools/build_neogeo_knowledge.py
assets/neogeo-catalogue.json
native/neogeo_input.h native/neogeo_lithogen.c native/neogeo_main.c native/neogeo_reference.h native/neogeo_reference.c
tools/neogeo_prototype.py tools/neogeo_qualification.py tests/test_neogeo.py docs/NEOGEO.md
retrorecomp/neogeo_codegen.py retrorecomp/neogeo_z80.py retrorecomp/neogeo_validation.py retrorecomp/m68000_state_rules.py retrorecomp/musashi_fixes.py
native/neogeo_native.c native/neogeo_native.h native/neogeo_z80_native.h native/neogeo_decode.c
native/neogeo_code_view.inc native/neogeo_board_checks.c tools/neogeo_board_selftest.py
native/neogeo_lspc_state.inc native/neogeo_sprite_decode.h native/neogeo_sprite_scan.h
native/neogeo_lspc_checks.c
native/neogeo_timer_checks.c native/neogeo_sound_checks.c native/neogeo_ym_checks.c
tools/neogeo_campaign.py
tools/neogeo_campaign_review.py
native/neogeo_m68000_checks.c native/neogeo_z80_checks.c
native/neogeo_host.c native/neogeo_host.h native/neogeo_state.c native/neogeo_state_validate.c native/neogeo_ym_state.inc
native/neogeo_ui_test.c native/neogeo_controls_checks.c native/neogeo_fixmask.h native/neogeo_fixmask_checks.c tools/neogeo_fixmask_selftest.py tests/test_neogeo_fixmask.py tests/test_neogeo_optimization.py
native/neogeo_persistence.c native/neogeo_persistence.h native/neogeo_persistence_checks.c
native/neogeo_path_io.h
tools/neogeo_persistence_selftest.py
tools/neogeo_state_selftest.py tools/neogeo_host_selftest.py tools/neogeo_controls_selftest.py tools/hostkit_shell_stubs.h
tools/neogeo_m68000_selftest.py tools/neogeo_z80_selftest.py tests/test_neogeo_native.py
retrorecomp/cps1.py retrorecomp/cps1_catalogue.py assets/cps1-catalogue.json
retrorecomp/capcom_catalogue.py retrorecomp/capcom_sets.py tools/mame_driver_parse.py retrorecomp/catalogue_record.py retrorecomp/catalogue_pins.py retrorecomp/stamp_units.py retrorecomp/machine_cores.py tests/test_machine_cores.py retrorecomp/core_records.py tests/test_core_records.py retrorecomp/gun_rows.py retrorecomp/pinned_files.py tests/test_gun_rows.py tests/gun_rows_reference.json retrorecomp/request_rows.py retrorecomp/md_rows.py retrorecomp/snes_rows.py retrorecomp/amiga_rows.py retrorecomp/nes_rows.py retrorecomp/cover_aliases.py tests/test_game_rows.py tests/game_rows_reference.json tests/test_pinned_files.py tests/test_sliced_files.py tests/test_shared_names_no_machine.py tests/test_module_forms.py
retrorecomp/systems/konami.py retrorecomp/konami_unit.py retrorecomp/konami_base.py retrorecomp/konami_tmnt2.py retrorecomp/konami_xmen.py retrorecomp/konami_rungun.py retrorecomp/konami_sets.py retrorecomp/konami_catalogue.py retrorecomp/konami_machine.py native/konami_machine/konami_arcade.c assets/konami-catalogue.json
tools/build_konami_catalogue.py licenses/konami-machine.md docs/KONAMI.md tests/test_konami.py
retrorecomp/systems/konami_gx400.py retrorecomp/gx400.py retrorecomp/konami_routes.py retrorecomp/gx400_board.py retrorecomp/gx400_catalogue.py assets/gx400-catalogue.json tools/build_gx400_catalogue.py
licenses/konami-gx400.md docs/KONAMI_GX400.md tests/test_gx400.py tools/gx400_chips_selftest.py native/gx400_machine/gx400_chip_checks.c native/gx400_machine/gx400_arcade.c
native/gx400_machine/gx400_board.c native/gx400_machine/gx400_board.h native/gx400_machine/gx400_video.c native/gx400_machine/gx400_video.h
native/gx400_machine/gx400_psg.c native/gx400_machine/gx400_psg.h native/k051649/k051649.c native/k051649/k051649.h native/ym_opl/ym_opl.cpp native/ym_opl/ym_opl.h retrorecomp/ym_opl.py
native/gx400_machine/vlm5030.c native/gx400_machine/vlm5030.h native/gx400_machine/vlm5030_tables.h native/konami_machine/konami_walk.h
retrorecomp/systems/sega_system16.py retrorecomp/sys16.py retrorecomp/sys16_catalogue.py retrorecomp/sys18_catalogue.py assets/sys16-catalogue.json assets/sys18-catalogue.json
tools/build_sys16_catalogue.py tests/test_sys16.py docs/SEGA_SYSTEM16.md licenses/sega-system16.md
native/upd7759/upd7759.h native/upd7759/upd7759.c native/upd7759_checks.c tools/upd7759_selftest.py licenses/sega-arcade.md tests/test_arcade_chips.py
native/rf5c68/rf5c68.h native/rf5c68/rf5c68.c native/sega_arcade/sega_io_5296.h native/sega_arcade/sega_io_5296.c native/sega_chip_checks.c
native/ym_opn/ym_opn.h native/ym_opn/ym_opn.cpp native/ym_opn_checks.cpp retrorecomp/ym_opm.py retrorecomp/ym_opn.py tools/ym_opn_selftest.py tools/sega_chips_selftest.py
native/sega_arcade/sega_315_5195.h native/sega_arcade/sega_315_5195.c native/sega_arcade/sega16_video.h native/sega_arcade/sega16_video.c native/sega16_checks.c
native/arcade_player/arcade_board.h native/arcade_player/arcade_core.h native/arcade_player/arcade_core.c native/arcade_player/arcade_main.c native/arcade_player/arcade_window.h
native/arcade_player/arcade_dip_page.h native/arcade_player/arcade_dip_page.c native/arcade_player/arcade_saves.h native/arcade_player/arcade_saves.c
native/arcade_player/arcade_hints.h native/arcade_player/arcade_hints.c retrorecomp/arcade_hints.py tests/test_arcade_hints.py tests/test_arcade_receipt.py
native/arcade_player/arcade_saves_checks.c tools/arcade_saves_selftest.py tests/test_arcade_saves.py
native/hostkit/adapters/rrhk_arcade.c native/arcade_player_checks.c retrorecomp/arcade_machine.py retrorecomp/arcade_regions.py retrorecomp/arcade_game.py retrorecomp/arcade_conversion.py
tools/arcade_player_selftest.py tests/test_arcade_player.py tools/arcade_states_check.py tests/test_arcade_states_check.py docs/ARCADE_PLAYER.md native/sys16_board.c
native/mcs48/mcs48.c native/mcs48/mcs48.h native/sys16_core.inc native/sys16a_machine.c
native/sys16_machine.h native/sys16b_machine.c native/sys18_machine.c native/sega_arcade/sega_vdp18.c native/sega_arcade/sega_vdp18.h native/sys16_probe.c native/sys16_probe_guns.h native/sys18_guns.h native/sys16_bat.h retrorecomp/sys16_board.py retrorecomp/sys16_project.py retrorecomp/sys18_board.py tools/sys16_probe.py tools/sys16_mame_compare.py tools/sega16_selftest.py
native/z80_board_cpu.h native/z80_board_cpu.c native/z80_board_checks.c retrorecomp/z80_boards.py tools/z80_boards_selftest.py tests/test_z80_boards.py
retrorecomp/konami_board.py tests/test_konami_board.py tools/konami_mame_compare.py tests/test_konami_mame_compare.py tools/konami_chips_selftest.py
native/konami_machine/k007232.c native/konami_machine/k007232.h native/konami_machine/k051960.c native/konami_machine/k051960.h native/konami_machine/k052109.c native/konami_machine/k052109.h native/konami_machine/konami_board.c native/konami_machine/konami_board.h native/konami_machine/konami_probe.c native/konami_machine/konami_chip_checks.c
native/konami_machine/er5911.c native/konami_machine/er5911.h native/konami_machine/k053245.c native/konami_machine/k053245.h native/konami_machine/k053260.c native/konami_machine/k053260.h native/konami_machine/k054000.c native/konami_machine/k054000.h native/konami_machine/konami_board1.c native/konami_machine/konami_board2.c native/konami_machine/konami_layers.c native/konami_machine/konami_layers.h native/konami_machine/k053936.h native/konami_machine/k054321.c native/konami_machine/k054321.h native/konami_machine/konami_board3.c native/konami_machine/konami_board4.c native/konami_machine/konami_volumes.h native/konami_machine/k053247.c native/konami_machine/k053247.h native/konami_machine/k054539.c native/konami_machine/k054539.h native/konami_machine/konami_internal.h native/konami_machine/konami_zoom.h native/konami_machine/sprite_cell.h
retrorecomp/systems/mega_cd.py retrorecomp/megacd.py retrorecomp/megacd_bios.py retrorecomp/megacd_disc.py retrorecomp/megacd_engine.py retrorecomp/megacd_conversion.py
licenses/segacdrecomp.md docs/MEGACD.md tests/test_megacd.py retrorecomp/megacd_build.py retrorecomp/megacd_patches.py retrorecomp/megacd_player.py retrorecomp/megacd_routes.py native/hostkit/adapters/rrhk_megacd.c
native/megacd_machine/megacd_backup.c native/megacd_machine/megacd_backup.h native/megacd_machine/megacd_format.c native/megacd_machine/megacd_main.c native/megacd_machine/megacd_sound.cpp native/megacd_machine/megacd_sound.h
native/megacd_machine/megacd_disc.c native/megacd_machine/megacd_disc.h native/megacd_machine/megacd_gun.c native/megacd_machine/megacd_gun.h native/megacd_machine/retro_console16.h native/megacd_machine/megacd_machine.c native/megacd_machine/megacd_machine.h native/megacd_machine/megacd_no_steps.c native/megacd_machine/megacd_probe.c native/megacd_machine/megacd_state.c native/megacd_machine/megacd_steps.c native/megacd_machine/megacd_z80.c native/megacd_machine/megacd_z80.h
retrorecomp/megacd_knowledge.py tests/test_megacd_knowledge.py tests/megacd_generator_pins.json tests/test_megacd_engine.py tests/test_megacd_receipt.py tools/megacd_machine_selftest.py tools/megacd_m68000_vectors.py
retrorecomp/cps2.py retrorecomp/cps2_catalogue.py assets/cps2-catalogue.json tools/build_cps2_catalogue.py tests/test_cps2.py
retrorecomp/cps2_crypt.py retrorecomp/cps2_knowledge.py retrorecomp/cps2_tables.py tools/build_cps2_tables.py tools/cps2_crypt_check.py tests/test_cps2_crypt.py tests/test_cps2_knowledge.py
retrorecomp/zip_sets.py tests/test_zip_sets.py
retrorecomp/systems/sega_32x.py retrorecomp/s32x.py tests/test_s32x_profile.py docs/SEGA_32X.md
retrorecomp/s32x_board.py tools/s32x_board_selftest.py tests/test_s32x_board.py licenses/s32x-machine.md
retrorecomp/s32x_build.py retrorecomp/s32x_conversion.py retrorecomp/s32x_patch.py retrorecomp/s32x_sh2.py tools/s32x_join_selftest.py tests/test_s32x_join.py native/s32x_machine/s32x_md.c native/s32x_machine/s32x_md.h native/s32x_machine/s32x_wait68.inc
native/s32x_machine/s32x_board.h native/s32x_machine/s32x_board.c native/s32x_machine/s32x_board_checks.c
retrorecomp/sh2_chain.py retrorecomp/sh2_core.py retrorecomp/sh2_decode.py tools/sh2_chain_selftest.py tests/test_sh2_chain.py licenses/sh2-recomp-core.md
native/sh2_chain/sh2_runtime.h native/sh2_chain/sh2_runtime.c native/sh2_chain/sh2_native_ops.h native/sh2_chain/sh2_chain_checks.c native/sh2_chain/sh2_decode_dump.c native/sh2_chain/sh2_onchip.c native/sh2_chain/sh2_onchip_checks.c
retrorecomp/systems/sega_system32.py retrorecomp/sys32.py retrorecomp/sys32_catalogue.py assets/sys32-catalogue.json tools/build_sys32_catalogue.py
licenses/sys32-mame.md docs/SYSTEM32.md tests/test_sys32_profile.py tests/test_sys32_v60.py
retrorecomp/sys32_board.py retrorecomp/sys32_mame.py retrorecomp/sys32_v60.py tools/sys32_probe.py tools/sys32_v60_selftest.py tools/sys32_v60_model.py tools/sys32_v60_vectors.py
native/sys32_machine/mame/corefloat.h native/sys32_machine/mame/emu.h native/sys32_machine/sys32_board.c native/sys32_machine/sys32_board.h
native/sys32_machine/sys32_eeprom.c native/sys32_machine/sys32_probe.c native/sys32_machine/sys32_sched.c native/sys32_machine/sys32_sched.h
native/sys32_machine/sys32_v60.cpp native/sys32_machine/sys32_v60.h native/sys32_machine/sys32_v60_checks.cpp
native/sys32_machine/sys32_native.cpp native/sys32_machine/sys32_native.h native/sys32_machine/sys32_sound.c native/sys32_machine/sys32_sound.h
native/sys32_machine/mame_v25/emu.h native/sys32_machine/mame_v25/endianness.h native/sys32_machine/mame_v25/logmacro.h native/sys32_machine/mame_v25/necdasm.h
native/sys32_machine/sys32_state.c native/sys32_machine/sys32_state.h native/sys32_machine/sys32_walk.c native/sys32_machine/sys32_extra.c native/sys32_machine/sys32_extra.h native/sys32_machine/sys32_gun_save.c native/sys32_machine/sys32_v25.cpp native/sys32_machine/sys32_v25.h
native/sys32_machine/sys32_arcade.cpp retrorecomp/sys32_machine.py tests/test_sys32_machine.py
native/sys32_machine/sys32_video.c native/sys32_machine/sys32_video.h retrorecomp/sys32_codegen.py tools/sys32_mame_compare.py tests/test_sys32_codegen.py tests/test_sys32_video.py
retrorecomp/systems/sega_system24.py retrorecomp/sys24.py retrorecomp/sys24_catalogue.py assets/sys24-catalogue.json tools/build_sys24_catalogue.py
licenses/sega-system24.md docs/SEGA_SYSTEM24.md tests/test_sys24.py retrorecomp/sys24_board.py native/sys24_board.c native/sys24_loader.c
native/sys24_machine.c native/sys24_machine.h native/sega_arcade/sega24_video.c native/sega_arcade/sega24_video.h
retrorecomp/systems/sega_yboard.py retrorecomp/yboard.py retrorecomp/yboard_catalogue.py assets/yboard-catalogue.json tools/build_yboard_catalogue.py
licenses/sega-yboard.md docs/SEGA_YBOARD.md tests/test_yboard.py tools/yboard_chips_selftest.py native/sega_yboard_chip_checks.c retrorecomp/yboard_board.py native/yboard_board.c native/yboard_machine.c native/yboard_machine.h
native/sega_arcade/sega_ysprite.c native/sega_arcade/sega_ysprite.h
retrorecomp/systems/sega_xboard.py retrorecomp/xboard.py retrorecomp/xboard_catalogue.py assets/xboard-catalogue.json tools/build_xboard_catalogue.py
licenses/sega-xboard.md docs/SEGA_XBOARD.md tests/test_xboard.py tools/xboard_chips_selftest.py native/sega_xboard_chip_checks.c
retrorecomp/xboard_board.py retrorecomp/board_places.py tests/test_board_places.py retrorecomp/sega_cabinets.py native/xboard_board.c native/xboard_machine.c native/xboard_machine.h native/sega_cabinet_probe.c tools/sega_cabinet_probe.py
native/mcs51/mcs51.c native/mcs51/mcs51.h native/sega_arcade/decrypt_tool.c native/sega_arcade/fd1089.c native/sega_arcade/fd1089.h native/sega_arcade/fd1094.c
native/sega_arcade/fd1094.h native/sega_arcade/sega_encrypted_68000.h native/sega_arcade/mc8123.c native/sega_arcade/mc8123.h native/sega_protection_checks.c tools/sega_protection_selftest.py retrorecomp/sega_decrypt.py
native/sega_arcade/sega_math.c native/sega_arcade/sega_math.h native/sega_math_checks.c tools/sega_math_selftest.py
native/segapcm/segapcm.c native/segapcm/segapcm.h native/sega_arcade/sega_road.c native/sega_arcade/sega_road.h native/sega_arcade/sega_xsprite.c native/sega_arcade/sega_xsprite.h
tools/build_cps1_catalogue.py licenses/cps1-machine.md tests/test_cps1.py
retrorecomp/cps1_board.py retrorecomp/cps1_build.py tests/test_cps1_board.py licenses/cps1-ymfm.md
native/cps1_machine.c native/cps1_cps2_board.inc native/cps1_machine.h native/cps1_oki.c native/cps1_oki.h native/cps1_eeprom.c native/cps1_eeprom.h native/cps1_persistence.c native/cps1_persistence.h
native/cps1_qsound.c native/cps1_qsound.h retrorecomp/cps1_qsound.py tests/test_cps1_qsound.py
tools/cps1_qsound_selftest.py native/cps1_qsound_checks.c tests/test_cps1_qsound_model.py
tools/cps1_persistence_selftest.py native/cps1_persistence_checks.c tests/test_cps1_persistence.py tools/cps1_snap_check.py
native/cps1_opm.cpp native/cps1_opm.h native/cps1_m68kconf.h native/cps1_probe.c
native/cps1_native.c native/cps1_native.h native/cps1_z80_native.h
retrorecomp/m68000_boards.py native/m68000_board_conf.h native/m68000_board_cpu.c native/m68000_board_cpu.h native/m68000_board_instance.h native/m68000_board_names.h
native/m68000_board_observe.c native/m68000_board_observe.h native/m68000_board_sched.c native/m68000_board_sched.h
native/m68000_board_checks.c native/m68000_board_forms_checks.c tools/m68000_boards_selftest.py tests/test_m68000_boards.py
native/cps1_vector_checks.c tools/cps1_vector_selftest.py tests/test_cps1_vectors.py tests/test_cps1_liveness.py
native/neogeo_vector_checks.c tools/neogeo_vector_selftest.py tests/test_neogeo_vectors.py tests/test_neogeo_liveness.py tests/test_neogeo_discovery_limits.py tests/test_neogeo_snapshot.py tools/neogeo_snapshot_probe.py tests/test_musashi_fixes.py
native/x68000_vector_checks.c tools/x68000_vector_selftest.py tests/test_x68000_vectors.py
tests/fixtures/m68k-groups/deviations-musashi-machines.json tools/x68000_owner_trial.py tools/vector_deviations.py tests/test_x68000_owner_trial.py tests/test_vector_groups_deviations.py
tests/test_x68000_hardware_check.py tests/test_x68000_session_check.py tests/test_x68000_media_session.py tests/x68000_media_session_harness.c
tests/test_x68000_colour.py tests/x68000_colour_harness.c
tools/x68000_mame_compare.py tests/test_x68000_mame_compare.py
tests/test_x68000_cmake.py
native/neogeo_z80_vector_checks.c tools/neogeo_z80_vector_selftest.py tests/test_neogeo_z80_vectors.py
native/cps1_z80_vector_checks.c tools/cps1_z80_vector_selftest.py tests/test_cps1_z80_vectors.py tests/test_z80_fixes.py
tools/cps1_mame_compare.py tests/test_cps1_mame_compare.py
retrorecomp/cps1_codegen.py tests/test_cps1_codegen.py
retrorecomp/dense_tables.py tests/test_dense_tables.py native/dense_table_emit.h
retrorecomp/cps1_kabuki.py tools/cps1_kabuki_check.py tools/cps1_kabuki_selftest.py native/cps1_kabuki_checks.c tests/test_cps1_kabuki.py
tools/cps1_eeprom_selftest.py native/cps1_eeprom_checks.c tests/test_cps1_eeprom.py
native/cps1_host.c native/cps1_host.h native/cps1_main.c retrorecomp/cps1_conversion.py
retrorecomp/cps1_knowledge.py tests/test_cps1_knowledge.py tests/cps1_generator_pins.json
retrorecomp/systems/cps1.py retrorecomp/systems/cps2.py tests/test_cps1_integration.py docs/CPS1.md docs/CPS2.md
tools/cps1_release_check.py tools/release_check.py tests/test_release_check.py
tools/campaign.py tools/campaign-risk-cases.json tests/test_campaign.py
native/retro_console16.h native/console16_main.c native/scanlines.h
native/hostkit/hostkit.h native/hostkit/hostkit_internal.h native/hostkit/hostkit_session.h retrorecomp/hostkit.py
native/hostkit/shell/rrhk_audio.c native/hostkit/shell/rrhk_events.c native/hostkit/shell/rrhk_input.c
native/hostkit/shell/rrhk_main.c native/hostkit/shell/rrhk_menu.c native/hostkit/shell/rrhk_options.c
native/hostkit/shell/rrhk_pointer.c native/hostkit/shell/rrhk_ring.c native/hostkit/shell/rrhk_session.inc
native/hostkit/shell/rrhk_chat.inc native/hostkit/shell/rrhk_crt_shader.inc native/hostkit/shell/rrhk_crts.inc native/hostkit/shell/rrhk_lcd_sameboy.inc native/hostkit/shell/rrhk_lcd_gbc.inc native/hostkit/shell/rrhk_crt_hyllian.inc native/hostkit/shell/rrhk_mice.inc native/hostkit/shell/rrhk_motion.inc
native/hostkit/shell/rrhk_resume.inc native/hostkit/shell/rrhk_script.inc native/hostkit/shell/rrhk_wheel.inc native/hostkit/shell/rrhk_light.inc native/hostkit/shell/rrhk_flash.inc native/hostkit/shell/rrhk_fit.inc native/hostkit/shell/rrhk_help.inc native/hostkit/shell/rrhk_padkeys.inc native/hostkit/shell/rrhk_profile_switch.inc native/hostkit/shell/rrhk_refresh.inc native/hostkit/shell/rrhk_rewind.inc native/hostkit/shell/rrhk_shot.inc native/hostkit/shell/rrhk_saves.inc native/hostkit/shell/rrhk_pack.inc
native/hostkit/shell/rrhk_timing.c
native/hostkit/shell/rrhk_video.c
native/hostkit/adapters/rrhk_md.c native/hostkit/adapters/rrhk_snes.c native/hostkit/adapters/rrhk_ng.c
native/hostkit/adapters/rrhk_cps1.c native/hostkit/adapters/rrhk_nes.c native/hostkit/adapters/rrhk_x68k.inc native/hostkit/adapters/rrhk_computer.inc native/hostkit/adapters/rrhk_sms.c native/hostkit/adapters/rrhk_gb.inc tools/hostkit_ab.py tools/hostkit_ab/hooks.c tools/hostkit_wheel_selftest.py tools/hostkit_wheel/checks.c tests/test_hostkit_wheel.py tests/test_hostkit.py tools/sega_states_selftest.py tests/test_sega_evidence.py tools/sega_bank_dispatch_check.py tools/sega_campaign.py tools/sega_cross_os.py tests/test_sega_cross_os.py
tools/hostkit_players_selftest.py tools/hostkit_players/checks.c tools/hostkit_players/cps1_stub.h tools/hostkit_players/dial.c tools/hostkit_players/hotplug.c tests/test_hostkit_players.py
tools/hostkit_capabilities_selftest.py tools/hostkit_capabilities/checks.c tests/test_hostkit_capabilities.py
tools/hostkit_resume_selftest.py tools/hostkit_resume/checks.c tests/test_hostkit_resume.py
tools/hostkit_fast_selftest.py tools/hostkit_fast/checks.c tests/test_hostkit_fast.py
tools/hostkit_profiles_selftest.py tools/hostkit_profiles/checks.c tests/test_hostkit_profiles.py
tools/hostkit_renderer_selftest.py tools/hostkit_renderer/checks.c tests/test_hostkit_renderer.py
tools/hostkit_guns_selftest.py tools/hostkit_guns/checks.c tools/hostkit_guns/motion.inc tests/test_hostkit_guns.py
native/hostkit/adapters/rrhk_keypad.inc native/hostkit/adapters/rrhk_sprite_option.inc tests/test_hostkit_ab.py tools/hostkit_keypad_selftest.py tools/hostkit_padkeys_selftest.py tools/hostkit_f1_selftest.py tools/hostkit_f1/page.c tests/test_hostkit_f1.py tools/hostkit_padkeys/checks.c tools/hostkit_padkeys/adapters.c tests/test_hostkit_padkeys.py tests/test_hotkey_sides.py tests/test_corner_strength.py tests/test_bridge_start_roms.py tests/test_quit_combination.py tools/hostkit_keypad/checks.c tests/test_hostkit_keypad.py tests/test_hostkit_rewind.py tests/test_shell_stub_selftests.py
tools/hostkit_session_selftest.py tools/hostkit_session/fake.c tests/test_hostkit_session.py
native/scanline_sdl.h native/display_settings.h
native/display_settings_checks.c tools/display_settings_selftest.py
tools/gameboy_display_selftest.py
native/console16_state.c native/console16_state.h native/md_portable_state.inc
retrorecomp/console16_state.py tools/console16_state_selftest.py
tools/state_checks.py tests/test_state_checks.py
native/md_backend.c native/md_decode_dump.c native/md_native_steps.h native/md_exception_decode.h native/md_step_dispatch.c
native/md_battery.c native/md_battery.h retrorecomp/megadrive_sram.py retrorecomp/megadrive_memory.py
native/md_cart.h native/md_cart.inc native/md_eeprom.h native/md_eeprom_checks.c
native/md_cart_checks.c native/md_mapper_checks.c
retrorecomp/megadrive_cart.py retrorecomp/megadrive_cartridges.py tools/megadrive_eeprom_selftest.py tools/megadrive_mapper_selftest.py
tools/megadrive_eeprom_state_selftest.py tools/megadrive_irq_collision_selftest.py tests/test_setup_lock.py
native/md_sram_checks.c tools/megadrive_sram_selftest.py tests/test_megadrive_sram.py
tools/megadrive_save_selftest.py
native/md_native_checks.c tools/megadrive_native_selftest.py tests/test_megadrive.py
native/md_cycle_checks.c tools/megadrive_cycles_selftest.py
native/md_exception_checks.c tools/megadrive_exception_selftest.py
tests/fixtures/md-exceptions/cases.json tests/fixtures/md-exceptions/LICENSE
docs/MEGADRIVE_CPU_EXCEPTIONS.md
native/snes_backend.c native/snes_native_steps.h native/snes_native_checks.c
native/snes_cpu/interrupt_checks.c native/snes_cpu/cpu_vector_checks.c native/snes_cpu/spc_vector_checks.c
tools/fetch_snes_vectors.py tools/snes_cpu_vector_selftest.py tests/test_snes_vectors.py
retrorecomp/snes_codegen.py retrorecomp/supernintendo.py
retrorecomp/snes_timing.py native/snes_timing.h
retrorecomp/snes_video.py
retrorecomp/snes_dma.py native/snes_dma.h native/snes_hdma.inc
retrorecomp/snes_bus.py native/snes_bus.h native/snes_bus.inc
retrorecomp/snes_ppu_bus.py native/snes_ppu_bus.inc
native/snes_ppu_cache.inc native/snes_ppu_cache_checks.c tools/snes_ppu_cache_selftest.py
retrorecomp/console16_optimization.py tests/test_console16_optimization.py
retrorecomp/megadrive_audio.py native/md_audio_loop.inc native/md_audio_bridge_checks.c
native/md_audio_resample.inc native/md_audio_mix.h native/md_audio_mix_checks.c
tools/megadrive_audio_bridge_selftest.py
native/snes_ppu_bus_checks.c tools/snes_ppu_bus_selftest.py
native/snes_bus_checks.c tools/snes_bus_selftest.py tests/test_snes_bus.py
retrorecomp/snes_chips.py retrorecomp/snes_gsu.py tools/snes_gsu_survey.py tests/test_snes_gsu.py
native/snes_dma_checks.c tools/snes_dma_selftest.py tests/test_snes_chips.py
native/snes_cpu/machine_checks.c tools/snes_machine_selftest.py
retrorecomp/snes_msu1.py retrorecomp/msu1_pack.py native/snes_msu1.c native/snes_msu1.h native/snes_cpu/msu1_checks.c
tools/snes_msu1_selftest.py tests/test_snes_msu1.py
retrorecomp/rom_patch.py retrorecomp/rom_patch_formats.py tests/test_rom_patch.py
retrorecomp/snes_multitap.py tools/snes_multitap_probe.py tests/test_snes_multitap.py tools/snes_digest_cross_os.py
native/snes_chip_checks.c tools/snes_chip_selftest.py
native/snes_superfx_checks.c tools/snes_superfx_selftest.py tools/snes_superfx_model.py
tools/snes_superfx_case.py tools/snes_superfx_library.py tools/snes_superfx_programs.py
tools/snes_superfx_mutations.py
tests/test_snes_superfx.py
retrorecomp/snes_routes.py tools/snes_packed_check.py tests/test_snes_gates.py
retrorecomp/snes_cart.py native/snes_cart.h native/snes_battery.c native/snes_battery.h
native/snes_cart_checks.c tools/snes_cart_selftest.py tests/test_snes_cart.py
tools/snes_ram_selftest.py
native/snes_video_checks.c tools/snes_video_selftest.py tools/snes_object_selftest.py
tests/test_snes_video.py
docs/SNES.md docs/SNES_SUPERFX.md docs/ATARI_ST_TRANSLATION.md
native/snes_timing_checks.c tools/snes_timing_selftest.py tests/test_snes_timing.py
retrorecomp/snes_spc.py native/snes_spc_native.h native/snes_spc_runtime.c
native/snes_spc_checks.c tools/snes_spc_selftest.py tests/test_snes_spc.py
retrorecomp/guns16.py retrorecomp/gun16_runtime.py
retrorecomp/megadrive_runtime.py native/md_ym_timers.h native/md_timing.h tools/megadrive_audio_selftest.py
native/md_timing_checks.c tools/megadrive_timing_selftest.py
native/console16_video.h native/md_video_checks.c tools/megadrive_video_selftest.py
native/md_raster_checks.c tools/megadrive_raster_selftest.py
docs/MEGADRIVE_VIDEO.md
retrorecomp/megadrive_fifo.py native/md_vdp_fifo.h native/md_vdp_fifo.inc
native/md_fifo_checks.c tools/megadrive_fifo_selftest.py tests/test_megadrive_fifo.py
retrorecomp/megadrive_dma.py native/md_vdp_dma.h native/md_vdp_dma.inc
retrorecomp/megadrive_read.py native/md_vdp_read.h native/md_vdp_read.inc
retrorecomp/megadrive_bus.py native/md_bus_scheduler.h native/md_z80_bus.inc
native/md_prefetch.h native/md_prefetch.inc native/md_prefetch_checks.c
native/md_prefetch_plan_checks.c tools/megadrive_prefetch_plan_selftest.py
tools/megadrive_prefetch_selftest.py tests/fixtures/md-prefetch/cases.json tests/fixtures/md-prefetch/authored.json tests/fixtures/md-prefetch/LICENSE
native/md_bcd_checks.c native/md_audio_locked_checks.c native/amiga_machine/moira_vector_maker.cpp tools/megadrive_moira_vectors.py tests/test_md_moira_vectors.py
tests/test_m68000_shifts.py tools/build_m68000_shift_fixture.py tests/fixtures/m68k-shifts/cases.json tests/fixtures/m68k-shifts/LICENSE
tests/test_megadrive_rules.py tests/test_m68k_groups_fixture.py tools/build_m68000_groups_fixture.py tools/megadrive_groups_selftest.py tools/megadrive_variant_cap_selftest.py tools/megadrive_mame_compare.py tools/megadrive_cross_os.py
tests/fixtures/m68k-groups/cases.json tests/fixtures/m68k-groups/deviations.json tests/fixtures/m68k-groups/LICENSE
docs/MEGADRIVE_PREFETCH.md
native/md_bus_checks.c tools/megadrive_bus_selftest.py
native/md_boundary_checks.c tools/megadrive_boundary_selftest.py
native/md_vdp_batch_checks.c tools/megadrive_vdp_batch_selftest.py
native/md_shadow_checks.c tools/megadrive_shadow_selftest.py
native/md_rollback_checks.c tools/megadrive_rollback_selftest.py retrorecomp/megadrive_rollback.py
retrorecomp/megadrive_multitap.py tests/test_megadrive_multitap.py
native/md_vdp_pixels.inc retrorecomp/megadrive_video.py
native/md_read_checks.c tools/megadrive_read_selftest.py tests/test_megadrive_read.py
native/md_dma_checks.c tools/megadrive_dma_selftest.py tests/test_megadrive_dma.py
retrorecomp/megadrive_z80.py native/md_z80_native.h native/md_z80_runtime.c
retrorecomp/megadrive_z80_timing.py tests/fixtures/z80_phases.json docs/MEGADRIVE_Z80_TIMING.md
native/md_z80_checks.c tools/megadrive_z80_selftest.py tests/test_megadrive_z80.py
native/md_z80_resume_checks.c tools/megadrive_z80_resume_selftest.py tools/megadrive_interrupt_selftest.py
retrorecomp/megadrive_hardware.py tools/megadrive_progression_selftest.py tests/test_megadrive_progression.py docs/MEGADRIVE_EEPROM.md docs/MEGADRIVE_MAPPERS.md
retrorecomp/megadrive_static.py tests/test_megadrive_static.py
native/gun16.h native/gun16.c native/gun16_checks.c
tools/gun16_selftest.py tests/test_guns16.py docs/GUNS_16BIT.md
tools/snes_native_selftest.py tools/snes_scheduler_selftest.py tools/snes_sa1_selftest.py tools/snes_saves_check.py tools/snes_exhirom_selftest.py tools/snes_cross_os.py tools/snes_route_captures.py tests/test_snes_cross_os.py tools/snes_game_saves_check.py retrorecomp/snes_evidence.py tests/test_snes_evidence.py tests/test_snes.py tests/test_megadrive_illegal_start.py tests/test_console16.py docs/CONSOLES_16BIT.md retrorecomp/random_routes.py tests/test_random_routes.py retrorecomp/scan_levels.py tests/test_scan_levels.py
native/gb_latency_checks.cpp tools/gameboy_latency_selftest.py
native/video_frame.h native/video_mode4.inc native/video_checks.c native/video_probe.c
native/lightphaser.c native/lightphaser.h native/lightphaser_checks.c
native/frame_stop_checks.c
native/gamestate.h native/gamestate.inc native/state_envelope.h native/state_io.h native/psg_state.inc native/psg_runs.inc
native/gamestate_checks.c tools/gamestate_selftest.py docs/GAME_STATES.md
native/gg_ext.h native/gg_ext_checks.c native/gg_link.inc tools/gg_ext_selftest.py tools/gg_link_selftest.py native/z80_nmi_checks.c tools/z80_nmi_selftest.py native/z80_chain_glue.inc retrorecomp/z80_chain_build.py native/sn76489/sn76489.c native/sn76489/sn76489.h native/sg1000_machine/sg1000_machine.c native/sg1000_machine/sg1000_machine.h native/sg1000_machine/sg1000_glue.inc native/sg1000_machine/sg1000_headless.inc native/sg1000_machine/sg1000_native_main.c native/sg1000_machine/sg1000_reference_main.c tests/test_z80_chain_glue.py native/sg1000_machine/sg1000_player.c native/sg1000_machine/sg1000_state_file.inc tools/sg1000_player_selftest.py tests/test_z80_chain_build.py
native/sms_cart_ram.inc native/z80_learned_set.h native/z80_learned_set_checks.c tools/z80_learn_cap_selftest.py tests/test_z80_learn_cap.py native/z80_costs_emit.c native/z80_costs_checks.c tools/z80_costs_selftest.py native/tms9918_sprite_checks.c tools/tms9918_sprite_selftest.py tests/test_tms9918_sprites.py native/z80_contention_checks.c tools/z80_contention_selftest.py retrorecomp/z80_timing.py tools/z80_timing_vectors.py tests/test_z80_timing.py retrorecomp/z80_timed.py tools/z80_timed_selftest.py tests/test_z80_timed.py native/z80_ports_emit.c native/z80_ports_checks.c tools/z80_ports_selftest.py retrorecomp/resource_rebuild.py tests/test_resource_rebuild.py native/z80_contention_gate.c tools/z80_contention_loop_selftest.py tests/test_z80_contention_loop.py
native/lazy_data_checks.c tools/lazy_data_selftest.py
native/presentation_checks.c tools/presentation_selftest.py
native/audio_output.inc native/audio_checks.c tools/audio_selftest.py
tests/test_artwork.py tests/test_batch.py tests/test_i18n.py
tests/test_library.py tests/test_publishing.py tests/test_updater.py tests/test_rom.py
tests/test_toolchain.py tests/test_build_config.py tests/test_build_tools_offer.py tests/test_legacy_compat.py tests/test_zz_datas_guard.py tools/toolchain_compare.py tools/nes_state_cross.py
tools/state16_cross.py tools/neogeo_state_cross.py tools/x68000_cross.py
tools/mixed_build_gate.py tests/test_mixed_build_gate.py
tools/selftest_build.py tests/test_selftest_build.py
tests/test_validation.py tests/test_publication.py
tests/test_peripherals.py
tests/test_updater_base.py
tools/banked_cpu_selftest.py tools/banked_selftest.py
tools/banked_vector_selftest.py tools/banked_verify.py tools/cpu_selftest.py
tools/fetch_z80_vectors.py tools/run_tests.py tests/test_run_tests.py
tools/host_selftest.py tools/icon_selftest.py tools/install_converter.py
tools/learning_selftest.py tools/package.ps1 tools/player2_selftest.py
tools/publishing_selftest.py tools/prepare_publication.py
tools/lightphaser_selftest.py tools/video_selftest.py docs/LIGHT_PHASER.md docs/VIDEO.md
native/sms_sprite_probe.c tools/sms_sprite_selftest.py
tools/frame_stop_selftest.py
tests/test_game_gear.py tests/test_game_boy.py
retrorecomp/cover_keyring.py tests/test_cover_keyring.py
tools/package_linux.py docs/LINUX.md licenses/Linux-desktop.md
retrorecomp/systems/sg1000.py retrorecomp/sg1000_rom.py retrorecomp/sg1000_conversion.py native/hostkit/adapters/rrhk_sg1000.inc docs/SG1000.md retrorecomp/systems/coleco.py retrorecomp/coleco_rom.py retrorecomp/coleco_bios.py retrorecomp/coleco_conversion.py docs/COLECOVISION.md tests/test_coleco_profile.py retrorecomp/coleco_build.py retrorecomp/coleco_routes.py native/hostkit/adapters/rrhk_coleco.inc native/coleco_machine/coleco_glue.inc native/coleco_machine/coleco_headless.inc native/coleco_machine/coleco_machine.c native/coleco_machine/coleco_machine.h native/coleco_machine/coleco_native_main.c native/coleco_machine/coleco_player.c native/coleco_machine/coleco_reference_main.c native/coleco_machine/coleco_state_file.inc tests/test_coleco_build.py tests/test_coleco_conversion.py tests/test_coleco_routes.py tools/coleco_authored.py tools/coleco_player_selftest.py tests/test_sg1000_profile.py retrorecomp/sg1000_build.py retrorecomp/sg1000_routes.py tests/test_sg1000_build.py tests/test_sg1000_routes.py tests/test_sg1000_conversion.py
retrorecomp/systems/sega_saturn.py retrorecomp/saturn.py retrorecomp/saturn_disc.py retrorecomp/saturn_title.py retrorecomp/saturn_build.py retrorecomp/saturn_conversion.py retrorecomp/saturn_bios.py retrorecomp/saturn_engine.py retrorecomp/saturn_files.py retrorecomp/saturn_learned.py retrorecomp/saturn_split.py retrorecomp/saturn_guns.py tests/test_saturn_bios.py tests/test_saturn_disc.py tests/test_saturn_engine.py tests/test_saturn_files.py tests/test_saturn_learned.py tests/test_saturn_conversion.py licenses/saturn-engine.md native/saturn_machine/patches/01-word-lanes.patch native/saturn_machine/patches/02-sh2-dma.patch native/saturn_machine/patches/03-machine-state.patch native/saturn_machine/patches/04-converter.patch native/saturn_machine/patches/05-sh2-core-word-lanes.patch native/saturn_machine/patches/06-boot-video-state.patch native/saturn_machine/patches/07-vdp1-list.patch native/saturn_machine/patches/08-scu-bus-wait.patch native/saturn_machine/patches/09-vdp1-late-change.patch native/saturn_machine/patches/10-vdp1-time-and-manual-dma.patch native/saturn_machine/patches/11-learn-programs.patch native/saturn_machine/patches/12-picture-bands.patch native/saturn_machine/patches/13-longer-evidence.patch native/saturn_machine/patches/14-cheaper-episodes.patch native/saturn_machine/patches/17-slice-at-event.patch native/saturn_machine/saturn_game.c native/saturn_machine/saturn_host.c native/saturn_machine/saturn_bands.c native/saturn_machine/saturn_host.h native/hostkit/adapters/rrhk_saturn.c
retrorecomp/anvil.py retrorecomp/anvil_git.py assets/anvil-sources.json tools/retro_anvil_sources.py tools/retro_anvil.py tools/retro_anvil_apply_check.py tests/test_anvil.py tests/test_anvil_git.py
""".split())
PUBLIC_SET = frozenset(PUBLIC_FILES)
# Every public converter module is frozen into the executable, including ones
# no application path imports yet (profiles in development): packaging passes
# these as hidden imports and audit_executable checks each against its source.
PUBLIC_MODULES = tuple(sorted(name[:-3].replace("/", ".").removesuffix(".__init__")
                              for name in PUBLIC_FILES if name.startswith("retrorecomp/") and name.endswith(".py")))


# Third-party modules the converter needs that PyInstaller's analysis can miss (none since the Tk window left: the window is the
# Rust program in gui/, bundled beside the modules, WINDOW_BINARY).
RUNTIME_MODULES = ()


def write_module_forms(directory: Path, source: Path = None) -> Path:
    """The table of module forms the frozen converter reads for its stamps (compilation_inputs.FORMS_RESOURCE, stamp label
    v4): every public module's form, from the public sources. Packaging bundles it at the executable's root."""
    from retrorecomp.compilation_inputs import FORMS_RESOURCE, forms_table
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / FORMS_RESOURCE
    table = forms_table(source or Path(__file__).resolve().parents[1], PUBLIC_MODULES)
    path.write_bytes((json.dumps(table, indent=0, sort_keys=True) + "\n").encode("ascii"))
    return path


# What the converter never uses is left out of the executable, so the onefile unpack at each start writes less (Arthur,
# 7 December 2026: the packed converter stood still about 4 s, most of it the unpack writing 2025 files). Tk and Tcl entirely
# (the window is the Rust program, WINDOW_BINARY; the converter shows no Tk window since 1.15), Pillow's Tk bridge, and Pillow's
# AVIF codec (no cover source serves AVIF; a picture it cannot read is a cover not found), 7.9 MB. audit_executable refuses an
# executable that carries them.
PACKAGING_EXCLUDED_MODULES = ("numpy", "PIL.AvifImagePlugin", "PIL._avif", "tkinter", "_tkinter", "PIL.ImageTk",
                              "PIL._tkinter_finder")
PACKAGING_EXCLUDED_PAYLOAD = ("_tcl_data/", "_tk_data/", "tcl8/", "PIL/_avif")
# The window (gui/, cargo build --release): bundled at the executable's root, started by retrorecomp/window.py from the unpack
# folder, so the download stays one file and an update replaces the window with the converter.
WINDOW_BINARY = "RetroRecomp-gui.exe" if os.name == "nt" else "RetroRecomp-gui"


def build_window(root: Path) -> Path:
    """`cargo build --release` of the window (gui/), for the packaging scripts; the path of the program it made."""
    import subprocess
    subprocess.run(["cargo", "build", "--release", "--locked"], cwd=root / "gui", check=True)
    target = Path(os.environ.get("CARGO_TARGET_DIR") or root / "gui" / "target")
    path = target / "release" / WINDOW_BINARY
    if not path.is_file():
        raise RuntimeError(f"The window was not built: {path}")
    return path


def packaging_exclude_args() -> list:
    """PyInstaller's arguments leaving PACKAGING_EXCLUDED_MODULES out (both packaging scripts)."""
    return [part for module in PACKAGING_EXCLUDED_MODULES for part in ("--exclude-module", module)]


def excluded_payload(name: str) -> bool:
    """True for a file of the executable that PACKAGING_EXCLUDED_PAYLOAD leaves out."""
    return name.replace("\\", "/").startswith(PACKAGING_EXCLUDED_PAYLOAD)


# The PyInstaller both packaging scripts check before building.
PYINSTALLER_VERSION = "6.22.3"


def write_module_hook(directory: Path) -> Path:
    """PyInstaller hook listing PUBLIC_MODULES (a command line would be too long on Windows)."""
    directory.mkdir(parents=True, exist_ok=True)
    hook = directory / "hook-retrorecomp.py"
    hook.write_text("hiddenimports = " + repr(list(PUBLIC_MODULES) + list(RUNTIME_MODULES)) + "\n", encoding="utf-8")
    return hook
# Each converter carries only the UPX build that packs its own games
# (retrorecomp/packing.py): the Windows one, or the Linux x86-64 one.
PACKERS = frozenset(("assets/tools/upx.exe", "assets/tools/upx-amd64_linux"))
PACKER = "assets/tools/upx.exe" if os.name == "nt" else "assets/tools/upx-amd64_linux"
# Public in the repository but never packaged: the maintainer campaigns' source
# for the shared base. The executable carries no compilation path; the base
# travels as Retro-Recomp-base.zip beside it.
UNBUNDLED_FILES = frozenset(("assets/compilation-knowledge.json.gz",))
# The X68000 generators the SDK stamp reads (x68000_conversion.SDK_TOOLS, checked by
# test_packing); the other public X68000 tools are development checks, never packaged.
X68000_SDK_TOOLS = ("x68000_native.py", "x68000_reference.py", "x68000_reference_check.py",
                    "x68000_base74.py", "x68000_state_hardware.py")
BUNDLED_FILES = frozenset(p for p in PUBLIC_FILES
                          if p not in UNBUNDLED_FILES
                          and (p.startswith(("native/", "assets/", "profiles/", "MEDIAS/trackers_chiploom/"))
                          or (p.startswith("licenses/") and p.endswith(".md"))
                          or p in {"LICENSE", "THIRD_PARTY_NOTICES.md"}
                          # X68000 generators: hashed into the SDK stamp, read as files by CMake.
                          or p.removeprefix("tools/") in X68000_SDK_TOOLS)
                          and (p not in PACKERS or p == PACKER))
TEXT_EXTENSIONS = {".py", ".md", ".c", ".cpp", ".h", ".inc", ".ps1", ".toml", ".yml", ".json", ".html", ".css"}
SENSITIVE = {
    "private drive path": re.compile(r"(?i)\b[A-Z]:[\\/](?:Users|Projects)[\\/]"),
    "private network path": re.compile(r"\\\\(?:\d{1,3}\.){3}\d{1,3}\\"),
    "GitHub credential": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    "GitHub fine-grained credential": re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    "API credential": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}"),
    "AWS credential": re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "literal password": re.compile(r"(?i)\b(?:password|api_key|access_token)\s*=\s*['\"][^'\"]{8,}['\"]"),
}


def check_public_file(name: str, data: bytes) -> None:
    """Fail with the rule name only, without printing sensitive contents."""
    if name not in PUBLIC_SET:
        raise ValueError(f"Not on the public allowlist: {name}")
    if name == 'assets/cover-references.json':
        from retrorecomp.cover_references import MAX_BYTES, validate_payload
        if len(data) > MAX_BYTES:
            raise ValueError('Cover references exceed their size limit.')
        validate_payload(json.loads(data))
    if name == 'assets/neogeo-catalogue.json':
        from retrorecomp.neogeo_catalogue import SHA256
        if hashlib.sha256(data).hexdigest()!=SHA256:
            raise ValueError('Neo Geo catalogue failed its integrity check.')
    if name == 'assets/cps1-catalogue.json':
        from retrorecomp.cps1_catalogue import SHA256
        if hashlib.sha256(data).hexdigest()!=SHA256:
            raise ValueError('CPS-1 catalogue failed its integrity check.')
    if name == 'assets/compilation-knowledge.json.gz':
        import gzip, io
        from retrorecomp.knowledge import MAX_BYTES, validate_payload
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Compilation knowledge exceeds its size limit.')
        validate_payload(json.loads(raw))
    if Path(name).suffix.lower() in TEXT_EXTENSIONS or name == "LICENSE":
        content = data.decode("utf-8-sig")
        for label, pattern in SENSITIVE.items():
            if pattern.search(content):
                raise ValueError(f"{name}: {label}")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def audit_sources(root: Path) -> dict:
    entries = []
    for name in PUBLIC_FILES:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or symbolic-link public file: {name}")
        data = path.read_bytes()
        check_public_file(name, data)
        entries.append({"path": name, "bytes": len(data), "sha256": digest(data)})
    return {"files": entries, "count": len(entries)}


def stage_sources(root: Path, target: Path) -> dict:
    report = audit_sources(root)
    if target == root or root.is_relative_to(target):
        raise ValueError("The public snapshot must be separate from the source root.")
    target.mkdir(parents=True, exist_ok=True)
    # Repeated preparation overwrites only approved files; never delete user data.
    for name in PUBLIC_FILES:
        dest = target / name
        if dest.is_symlink() or not dest.resolve().is_relative_to(target.resolve()):
            raise ValueError(f"Unsafe snapshot path: {name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, dest)
    audit_sources(target)
    extras = [p.relative_to(target).as_posix() for p in target.rglob("*")
              if p.is_file() and p.relative_to(target).as_posix() not in PUBLIC_SET
              and not any(part in {".git", ".build", "Export", "__pycache__"}
                          for part in p.relative_to(target).parts)]
    if extras:
        raise ValueError(f"Unexpected snapshot files: {extras}")
    return report


def audit_staged(root: Path) -> dict:
    names = subprocess.check_output(["git", "diff", "--cached", "--name-only",
                                     "--diff-filter=ACMR", "-z"], cwd=root)
    paths = [p.decode("utf-8") for p in names.split(b"\0") if p]
    for name in paths:
        data = subprocess.check_output(["git", "show", f":{name}"], cwd=root)
        check_public_file(name, data)
    return {"staged_count": len(paths), "staged_files": paths}


def audit_tracked(root: Path) -> dict:
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    paths = [p.decode("utf-8") for p in names.split(b"\0") if p]
    for name in paths:
        if name not in PUBLIC_SET:
            raise ValueError(f"Not on the public allowlist: {name}")
        check_public_file(name, (root / name).read_bytes())
    missing = sorted(PUBLIC_SET.difference(paths))
    if missing:         # on this disk perhaps, but a clone has not got it (a new file .gitignore hides)
        raise ValueError(f"On the public allowlist, not in git: {', '.join(missing)}")
    return {"tracked_count": len(paths), "tracked_files": paths}


class _FolderArchive:
    """A folder build's files (PyInstaller --onedir, `contents`: its _internal folder) read like a onefile archive's: its
    executable's own archive holds the Python modules, the folder the rest."""

    def __init__(self, archive, contents: Path):
        self.archive, self.contents = archive, contents
        self.toc = dict(archive.toc)
        for path in sorted(contents.rglob('*')):
            if path.is_file():
                self.toc.setdefault(path.relative_to(contents).as_posix(), None)

    def extract(self, name):
        if self.archive.toc.get(name) is not None:
            return self.archive.extract(name)
        return (self.contents / name).read_bytes()

    def open_embedded_archive(self, name):
        if name in self.archive.toc:
            return self.archive.open_embedded_archive(name)
        from PyInstaller.archive.readers import ZlibArchiveReader
        return ZlibArchiveReader(str(self.contents / name))


def audit_executable(executable: Path, source: Path, contents: Path | None = None) -> dict:
    """Inspect decompressed PyInstaller assets and our compiled Python modules. `contents`: the _internal folder of a
    folder build (tools/package_linux.py), whose files are beside the executable rather than inside it."""
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(executable))
    if contents is not None:
        archive = _FolderArchive(archive, contents)
    bundled = {}
    audio = []
    gamepads = []
    for original in archive.toc:
        name = original.replace("\\", "/")
        if excluded_payload(name):
            raise ValueError(f"The executable carries a file it leaves out (PACKAGING_EXCLUDED_PAYLOAD): {name}")
        if name.startswith('player-runtime/'):
            leaf = Path(name).name
            if leaf not in ('retro_gamepad.dll', 'libretro_gamepad.so'):
                raise ValueError('Unexpected controller library: ' + name)
            built = source / '.build/player-gamepad/runtime' / leaf
            if not built.is_file() or archive.extract(original) != built.read_bytes():
                raise ValueError('Controller library differs from native build: ' + name)
            gamepads.append(name)
        if name.startswith('credits-runtime/'):
            leaf = Path(name).name
            if leaf not in ('retro_credits.dll', 'libretro_credits.so'):
                raise ValueError('Unexpected credits audio library: ' + name)
            built = source / '.build/credits-audio/runtime' / leaf
            if not built.is_file() or archive.extract(original) != built.read_bytes():
                raise ValueError('Credits audio differs from the native build: ' + name)
            audio.append(name)
        if name.startswith(("native/", "assets/", "profiles/", "licenses/", "MEDIAS/trackers_chiploom/",
                            "tools/x68000_")) or name in {"LICENSE", "THIRD_PARTY_NOTICES.md"}:
            if name not in BUNDLED_FILES:
                raise ValueError(f"Unexpected executable payload: {name}")
            data = archive.extract(original)
            if data != (source / name).read_bytes():
                raise ValueError(f"Executable payload differs from public source: {name}")
            if name == 'assets/cover-references.json':
                check_public_file(name, data)
            bundled[name] = digest(data)
        if name.lower().endswith((".sms", ".gg", ".gb", ".nes", ".fds", ".rom", ".bin",
                                  ".sfc", ".smc", ".gen", ".smd", ".neo", ".rrfb",
                                  ".rrstate", ".rrsave", ".manifest", ".patterns", "bios.zip")):
            raise ValueError(f"Game data in executable: {name}")
    if set(bundled) != BUNDLED_FILES:
        raise ValueError("The executable is missing public resources.")
    if len(audio) != 1:
        raise ValueError('The executable needs exactly one native credits player.')
    if len(gamepads) != 1:
        raise ValueError('The executable needs exactly one controller bridge.')
    pyz = archive.open_embedded_archive("PYZ.pyz")
    for module in PACKAGING_EXCLUDED_MODULES:
        if module in pyz.toc:
            raise ValueError(f"The executable carries a module it leaves out (PACKAGING_EXCLUDED_MODULES): {module}")
    modules = []
    for module in PUBLIC_MODULES:
        name = module.replace(".", "/") + ("/__init__.py" if (source / module.replace(".", "/")).is_dir() else ".py")
        actual = pyz.extract(module)
        expected = compile((source / name).read_text(encoding="utf-8-sig"),
                           actual.co_filename, "exec", dont_inherit=True, optimize=0)
        if actual != expected:
            raise ValueError(f"Frozen Python differs from public source: {module}")
        modules.append(module)
    # The forms its stamps read (stamp label v4) are those of the public sources, for every public module.
    from retrorecomp.compilation_inputs import FORMS_RESOURCE, forms_table
    try:
        carried = json.loads(archive.extract(FORMS_RESOURCE))
    except Exception as error:
        raise ValueError(f"The executable lacks its module forms ({FORMS_RESOURCE}).") from error
    if carried != forms_table(source, PUBLIC_MODULES):
        raise ValueError(f"The executable's module forms ({FORMS_RESOURCE}) differ from the public sources.")
    for module in RUNTIME_MODULES:
        try:
            pyz.extract(module)
        except Exception as error:
            raise ValueError(f"The executable lacks a module its interface needs: {module}") from error
    entry = marshal.loads(archive.extract("RetroRecomp"))
    expected = compile((source / "RetroRecomp.py").read_text(encoding="utf-8-sig"),
                       entry.co_filename, "exec", dont_inherit=True, optimize=0)
    if entry != expected:
        raise ValueError("Frozen entrypoint differs from public source.")
    return {"archive_entries": len(archive.toc), "resources": bundled,
            "modules": modules, "sha256": digest(executable.read_bytes())}


CONVERTER_NAME = "Retro-Recomp.exe" if os.name == "nt" else "Retro-Recomp"


def make_one_file(window: Path, folder: Path, destination: Path, source: Path, *, icon: Path | None = None,
                  version_file: Path | None = None) -> dict:
    """The one file both packaging scripts publish: the window (build_window), with the converter's PyInstaller folder build
    (`folder`) appended (tools/runtime_payload.py; gui/src/runtime.rs unpacks it once). The folder is audited first. On
    Windows the window takes the converter's icon and version details, which Explorer shows for the file."""
    from tools import runtime_payload
    proof = audit_executable(folder / CONVERTER_NAME, source, folder / "_internal")
    head = destination.with_name(destination.name + ".window")
    shutil.copyfile(window, head)
    try:
        if os.name == "nt":
            from PyInstaller import config as pyinstaller_config
            from PyInstaller.utils.win32 import icon as icons, versioninfo
            # CopyIcons reads PyInstaller's work folder even for a plain .ico; outside a PyInstaller run nobody set it (KeyError).
            pyinstaller_config.CONF.setdefault("workpath", tempfile.gettempdir())
            if icon is not None:
                icons.CopyIcons(str(head), str(icon))
            if version_file is not None:
                versioninfo.write_version_info_to_executable(
                    str(head), versioninfo.load_version_info_from_text_file(str(version_file)))
        build = runtime_payload.write(head, folder, destination)
    finally:
        head.unlink(missing_ok=True)
    data = destination.read_bytes()
    records = runtime_payload.read(data)
    program = records.get(CONVERTER_NAME)
    if program is None or (os.name != "nt" and program[0] != runtime_payload.EXECUTABLE) or "_internal/" + PACKER not in records:
        raise ValueError("The appended converter lacks its program or its packer.")
    proof.update(build=build, sha256=digest(data), bytes=len(data))
    return proof


def audit_one_file(executable: Path, source: Path) -> dict:
    """audit_executable for a one file (make_one_file): its appended converter, unpacked to a scratch folder."""
    import tempfile
    from tools import runtime_payload
    data = executable.read_bytes()
    with tempfile.TemporaryDirectory(prefix="rr-one-file-") as scratch:
        folder = Path(scratch)
        for name, (kind, content) in runtime_payload.read(data).items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if kind == runtime_payload.LINK:
                continue        # a second name for a file the audit reads under its first
            path.write_bytes(content)
        proof = audit_executable(folder / CONVERTER_NAME, source, folder / "_internal")
    proof.update(build=runtime_payload.read_trailer(data)[2], sha256=digest(data))
    return proof


def make_standalone(source: Path, executable: Path, target: Path) -> dict:
    """Publish the converter as a single EXE with linked source and bundled notices."""
    from tools import runtime_payload
    with executable.open("rb") as file:
        file.seek(max(0, executable.stat().st_size - runtime_payload.TRAILER.size))
        one_file = file.read().endswith(runtime_payload.MAGIC)
    proof = audit_one_file(executable, source) if one_file else audit_executable(executable, source)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.exe.pending')
    shutil.copyfile(executable, temporary)
    temporary.replace(target)
    sha = digest(target.read_bytes())
    return {"exe": str(target), "sha256": sha, "bytes": target.stat().st_size,
            "executable": proof}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--stage", type=Path, help="Create an allowlisted public source snapshot.")
    parser.add_argument("--staged", action="store_true", help="Audit outgoing Git index files.")
    parser.add_argument("--tracked", action="store_true", help="Audit all tracked public files (CI).")
    parser.add_argument("--exe", type=Path, help="Clean converter to inspect for --standalone.")
    parser.add_argument("--standalone", type=Path, help="Write a single-file converter.")
    parser.add_argument("--report", type=Path, help="Write a local JSON audit (never bundled).")
    args = parser.parse_args()
    root = args.source.resolve()
    report = {"version": VERSION, "source": audit_sources(root)}
    if args.staged:
        report["git"] = audit_staged(root)
    if args.tracked:
        report["tracked"] = audit_tracked(root)
    if args.stage:
        report["snapshot"] = stage_sources(root, args.stage.resolve())
    if args.standalone:
        if not args.exe:
            parser.error("--standalone requires --exe")
        report["standalone"] = make_standalone(root, args.exe.resolve(), args.standalone.resolve())
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"public_files": report["source"]["count"],
                      "snapshot": str(args.stage) if args.stage else None,
                      "staged_files": report.get("git", {}).get("staged_count"),
                      "standalone": report.get("standalone", {}).get("exe"),
                      "sha256": report.get("standalone", {}).get("sha256")}, indent=2))


if __name__ == "__main__":
    main()
