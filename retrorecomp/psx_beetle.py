"""Beetle PSX at its pin, prepared for Retro-Recomp at build time (MIT script; the files it copies stay under their own licences).

The PlayStation machine is Beetle PSX (libretro/beetle-psx-libretro, derived from Mednafen: GPL-2.0-or-later for the files that say
so, GPL v2 for the files that say nothing, so the game executable is treated as GPL-2.0-only as a whole). The converter clones it
at the pinned revision into the workspace's `.deps` and copies the files the game compiles into a build folder; nothing else of the
repository is built. Left out on purpose (licences/AGENTS decisions of 6 November 2026, .build/psx-study/agent-beetle.md):

* `mednafen/cdrom/CDAccess_PBP.c`: it embeds GPL-3.0 code (KIRK, amctrl) and PlayStation Portable keys. EBOOTs are read by our
  own reader (retrorecomp/psx_disc.py) and reach the core as raw sectors through the disc pack.
* `deps/lightrec`, `deps/lightning` (LGPL-2.1+ / LGPL-3.0+): the dynamic recompiler; the core's interpreter runs instead.
* `parallel-psx` (Apache-2.0 SPIRV-Cross and an Apache-2.0 copy of the Vulkan headers), `rhi/rhi_spirv_reflect.cpp` (SPIRV-Cross's
  user) and the HDR display transform (`rhi/hdr_transform.c`, `rhi/hdr_aces2.c` and their tables: no notice, tables transcribed from
  the Academy's ACES code and one derived from Blender's). The Vulkan renderer itself is compiled (1.7.7: `rhi/rhi_lib_vulkan.c`
  and `rhi/rhi_upscaler.c`, MIT, the parallel-psx renderer folded in, with its prebuilt shaders): our own
  `native/psx_machine/psx_spirv_reflect.c` reads the shaders' layout in SPIRV-Cross's place, `native/psx_machine/psx_hdr_none.c`
  answers "off" for HDR, and the Vulkan headers come from Khronos's own repository, under MIT (`VULKAN_HEADERS_REV`). The software
  renderer is the reference: every check of a conversion runs it. The OpenGL renderer (`rhi/rhi_lib_gl.c`) is not compiled.

Each replacement below must find its pinned text exactly once, so an upstream change fails loudly instead of building something
else; our changes to a GPL file are GPL like it (licenses/beetle-psx.md).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .core import serialized_setup
from .paths import ASSETS, ROOT

OWN = ASSETS / 'native' / 'psx_machine'    # our own files compiled with the machine (OWN_SOURCES)

BEETLE_REPOSITORY = 'https://github.com/libretro/beetle-psx-libretro.git'
BEETLE_REV = 'b76bfc5f3ea1e4894aa4dda5682cb3326d977921'
# The Vulkan headers the renderer compiles against: Khronos's own repository, tag v1.4.368, whose headers say "Apache-2.0 OR
# MIT" (taken under MIT: the game is GPL-2.0-only). Beetle's bundled copy (parallel-psx/khronos, 1.1.95) is Apache-2.0 only.
VULKAN_HEADERS_REPOSITORY = 'https://github.com/KhronosGroup/Vulkan-Headers.git'
VULKAN_HEADERS_REV = '88487f687f3100ebe1d3559a8a34d971ee85b977'
# The headers a game compiles (vulkan.h includes no platform header unless a VK_USE_PLATFORM_ macro asks: none does), the
# video codec headers vulkan_core.h includes, and the licence.
VULKAN_HEADERS = ('include/vulkan/vulkan.h', 'include/vulkan/vulkan_core.h', 'include/vulkan/vk_platform.h', 'LICENSE.md')
VULKAN_HEADER_FOLDERS = ('include/vk_video',)
FORMAT = 1

# The C files of the software-rendered machine (Beetle's Makefile.common with HAVE_CHD=0, HAVE_LIGHTREC=0, no HW, no PBP,
# NEED_THREADING=0), in its order; the headers they include are copied with their folders.
SOURCES = (
    'mednafen/psx/cpu.c', 'mednafen/psx/cdc.c', 'mednafen/psx/vcd.c',
    'libretro-common/formats/mpeg1/rmpeg1_ps.c', 'libretro-common/formats/mpeg1/rmpeg1_video.c',
    'libretro-common/formats/mp3/rmp3.c', 'mednafen/psx/frontio.c', 'mednafen/psx/gpu.c',
    'libretro-common/formats/vorbis/rvorbis.c',
    'mednafen/cdrom/CDAccess.c', 'mednafen/cdrom/CDAccess_CCD.c', 'mednafen/cdrom/CDAccess_Image.c',
    'mednafen/cdrom/audioreader.c', 'mednafen/cdrom/cdromif.c', 'mednafen/cdrom/cdaccess_track.c',
    'mednafen/cdrom/CDUtility.c', 'mednafen/cdrom/galois.c', 'mednafen/cdrom/l-ec.c', 'mednafen/cdrom/lec.c',
    'mednafen/cdrom/recover-raw.c', 'mednafen/cdrom/edc_crc32.c',
    'libretro.c', 'libretro_game_database.c',
    'mednafen/mempatcher.c', 'mednafen/general.c', 'mednafen/error.c', 'mednafen/video/Deinterlacer.c',
    'input.c', 'mc_async.c', 'input_compatibility.c',
    'mednafen/psx/dma.c', 'mednafen/psx/gpu_polygon_sub.c', 'mednafen/psx/gte.c', 'mednafen/psx/irq.c',
    'mednafen/psx/mdec.c', 'mednafen/psx/sio.c', 'mednafen/psx/spu.c', 'mednafen/psx/timer.c',
    'rhi/rhi_intf.c', 'rhi/hdr_display.c', 'rhi/rhi_defer.c',
    'mednafen/cdstream.c', 'mednafen/settings.c', 'mednafen/state.c',
    'libretro-common/streams/file_stream.c', 'libretro-common/streams/file_stream_transforms.c',
    'libretro-common/file/file_path.c', 'libretro-common/file/file_path_io.c', 'libretro-common/file/retro_dirent.c',
    'libretro-common/vfs/vfs_implementation.c', 'libretro-common/lists/dir_list.c', 'libretro-common/lists/string_list.c',
    'libretro-common/string/stdstring.c', 'libretro-common/string/rstrtod.c', 'libretro-common/compat/compat_strl.c',
    'libretro-common/compat/fopen_utf8.c', 'libretro-common/compat/compat_strcasestr.c',
    'libretro-common/compat/compat_posix_string.c', 'libretro-common/encodings/encoding_utf.c',
    'libretro-common/encodings/encoding_crc32.c', 'libretro-common/memmap/memalign.c', 'libretro-common/time/rtime.c',
    'libretro-common/hash/lrc_hash.c', 'libretro-common/formats/data_transfer.c', 'libretro-common/streams/data_transfer_file.c', 'libretro-common/memmap/memmap.c',
    'pgxp/pgxp_cpu.c', 'pgxp/pgxp_gpu.c', 'pgxp/pgxp_gte.c', 'pgxp/pgxp_main.c', 'pgxp/pgxp_mem.c', 'pgxp/pgxp_value.c',
    # The frontend's virtual file system (the disc is served from the game's pack) and the MIT inflater of its EBOOT blocks.
    'libretro-common/vfs/vfs_hybrid.c', 'libretro-common/encodings/encoding_deflate.c',
    # Referenced by the CD reader and the file layer even when they run synchronously (cd_access_method=sync starts no
    # thread), and the CPU-feature probe the inflater asks.
    'libretro-common/rthreads/rthreads.c', 'libretro-common/rthreads/retro_eventcount.c',
    'libretro-common/queues/retro_spsc.c', 'libretro-common/queues/retro_waitable_spsc.c',
    'libretro-common/features/features_cpu.c',
    # The Vulkan renderer (1.7.7) and what it calls: the texture tracker and its image decoders (the HD texture replacement is
    # never asked for: no file is given), the streams they read through.
    'rhi/rhi_lib_vulkan.c', 'rhi/rhi_upscaler.c', 'rhi/rhi_tt.c', 'rhi/tt_io_channel.c',
    'libretro-common/formats/image_texture.c', 'libretro-common/streams/image_texture_file.c', 'libretro-common/formats/image_transfer.c', 'libretro-common/formats/png/rpng.c',
    'libretro-common/formats/png/rpng_encode.c', 'libretro-common/file/rpng_file.c', 'libretro-common/formats/png/rpng_apng.c',
    'libretro-common/formats/jpeg/rjpeg.c', 'libretro-common/formats/bmp/rbmp.c', 'libretro-common/formats/tga/rtga.c',
    'libretro-common/formats/webp/rwebp.c', 'libretro-common/formats/vp8/rvp8.c', 'libretro-common/formats/dds/rdds.c',
    'libretro-common/streams/trans_stream.c', 'libretro-common/streams/trans_stream_deflate.c',
    'libretro-common/streams/trans_stream_pipe.c', 'libretro-common/streams/interface_stream.c',
    'libretro-common/streams/memory_stream.c',
)
# Our own files compiled with the machine (native/psx_machine): the shaders' resource layout and HDR switched off (see above).
OWN_SOURCES = ('psx_spirv_reflect.c', 'psx_hdr_none.c')
# Folders copied whole (headers, files included by other files: gpu.c includes gpu_polygon.c, gpu_sprite.c, gpu_line.c).
FOLDERS = ('mednafen', 'libretro-common', 'pgxp', 'rhi', 'deps/openbios', 'include')
FILES = ('COPYING', 'libretro_core_options.h', 'libretro_core_options_intl.h', 'libretro_options.h', 'libretro_cbs.h',
         'libretro_game_database.h', 'input.h', 'input_compatibility.h', 'mc_async.h', 'osd_message.h',
         'beetle_psx_globals.h', 'database/psx_games.inc')
# Files of the copied folders that are never compiled nor shipped with the sources (licence reasons above).
EXCLUDED = ('mednafen/cdrom/CDAccess_PBP.c', 'mednafen/cdrom/CDAccess_PBP.h',
            'rhi/rhi_spirv_reflect.cpp', 'rhi/hdr_transform.c', 'rhi/hdr_aces2.c', 'rhi/hdr_aces2.h',
            'rhi/hdr_filmic_contrast.h', 'rhi/hdr_filmic_desat.h')
DEFINES = ('__LIBRETRO__', 'NEED_CD', 'NEED_DEINTERLACER', 'WANT_32BPP', 'MEDNAFEN_VERSION_NUMERIC=9386', 'STDC_HEADERS',
           '__STDC_LIMIT_MACROS', '__STDC_CONSTANT_MACROS', '_FILE_OFFSET_BITS=64',
           # the Vulkan renderer (Beetle's Makefile with HAVE_VULKAN=1: HAVE_HW and the texture tracker's decoders)
           'HAVE_VULKAN', 'HAVE_HW', 'TEXTURE_DUMPING_ENABLED', 'HAVE_RPNG', 'HAVE_RJPEG', 'HAVE_RBMP', 'HAVE_RTGA', 'HAVE_RWEBP',
           'HAVE_RDDS',
           # two enum sizes of the Vulkan 1.1 headers Beetle was written against, gone from today's (VK_IMAGE_TYPE_3D + 1 and
           # VK_IMAGE_VIEW_TYPE_CUBE_ARRAY + 1): the renderer uses them as "none" markers
           'VK_IMAGE_TYPE_RANGE_SIZE=3', 'VK_IMAGE_VIEW_TYPE_RANGE_SIZE=7')
INCLUDES = ('.', 'mednafen', 'mednafen/include', 'libretro-common/include', 'rhi', 'khronos/include')

REPLACEMENTS: list[tuple[str, str, str]] = [
    # The lid as the machine has it: the core kept a second copy of it that a loaded state did not update, so a disc change after a
    # state taken in another one could open the lid instead of closing it (20 December 2026).
    ('libretro.c',
     'static bool disk_set_eject_state(bool ejected)\n{\n',
     'static bool disk_set_eject_state(bool ejected)\n{\n'
     '   /* Retro-Recomp modification (GPL-2.0, like this file): a loaded state moves the lid (see retrorecomp/psx_beetle.py). */\n'
     '   eject_state = CD_TrayOpen;\n'),
    # A 2,048-byte sector image (.iso) is given to the core as Mode 2 Form 1, the mode of a PlayStation disc's files: Beetle read the
    # bytes and left the sector without its header, and the checksum it computes for such sectors was wrong (the table shifted before
    # looking at the top bit), so its own reader refused them: the console saw an audio disc and no game started (20 December 2026).
    ('mednafen/cdrom/lec.c',
     '         r <<= 1;\n         if ((r & 0x80000000) != 0)\n            r ^= EDC_POLY;\n',
     '         /* Retro-Recomp modification (GPL-2.0, like this file): the top bit is the one shifted out. */\n'
     '         const bool out = (r & 0x80000000) != 0;\n'
     '         r <<= 1;\n         if (out)\n            r ^= EDC_POLY;\n'),
    ('mednafen/cdrom/CDAccess_Image.c',
     '                     /*encode_mode2_form1_sector(lba + 150, buf);*/\n',
     '                     /* Retro-Recomp modification (GPL-2.0, like this file): the sub-header of a data sector, then the header and\n'
     '                      * the checks of the sector (see retrorecomp/psx_beetle.py). */\n'
     '                     memset(buf + 16, 0, 8);\n'
     '                     buf[18] = buf[22] = 0x08;\n'
     '                     encode_mode2_form1_sector(lba + 150, buf);\n'),
    # The player's BIOS comes from memory (it is embedded in the game), never from a file: the session sets rr_psx_bios_data
    # before loading the disc; NULL keeps Beetle's own behaviour (its built-in OpenBIOS when no BIOS file is found).
    ('libretro.c',
     '   if (BIOSFile)\n   {\n      int64_t bios_size      = filestream_get_size(BIOSFile);',
     '   /* Retro-Recomp modification (GPL-2.0, like this file): the BIOS embedded in the game, given by the host. */\n'
     '   if (rr_psx_bios_data)\n   {\n'
     '      if (BIOSFile)\n         filestream_close(BIOSFile);\n'
     '      bios_addr_mask       = BIOS_SIZE_STD - 1;\n'
     '      bios_mapped_size     = BIOS_SIZE_STD;\n'
     '      psx_bios_is_scph5903 = false;\n'
     '      memset(BIOSROM->data8, 0, BIOS_SIZE);\n'
     '      memcpy(BIOSROM->data8, rr_psx_bios_data, BIOS_SIZE_STD);\n'
     '   }\n'
     '   else if (BIOSFile)\n   {\n      int64_t bios_size      = filestream_get_size(BIOSFile);'),
    ('libretro.c',
     '#include <vfs/vfs_hybrid.h>\n',
     '#include <vfs/vfs_hybrid.h>\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): the BIOS image the host gives (512 KiB), NULL: none. */\n'
     'const unsigned char *rr_psx_bios_data = NULL;\n'),
    # Every instruction the CPU runs is fetched here once (the loop head, the replicated dispatch and the native steps all
    # call it, so the instruction cache and its timing stay the core's); the native steps count theirs, the rest are
    # interpreted. The step hook (after each fetch of the interpreter) enters the native step of the fetched address, when
    # the game has one (RR_PSX_NATIVE, the slices written by retrorecomp/psx_native.py), and records the interpreted
    # instructions: all of them in the conversion's observing build (RR_PSX_OBSERVE), and in the game the ones its native
    # steps did not hold (the session keeps them as runtime hints for the next conversion, when the player records them).
    ('mednafen/psx/cpu.c',
     'static INLINE uint32_t ReadInstruction(int32_t *timestamp, uint32_t address)\n{\n   uint32_t instr;\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): instructions fetched (every instruction the CPU runs), the\n'
     ' * share of them run by the game\'s native steps, and the hook of those steps after each fetch of the interpreter. */\n'
     'uint64_t rr_psx_fetched_count = 0;\n'
     'uint64_t rr_psx_native_count = 0;\n'
     '/* Fetches that run no instruction: the interrupt entry (the instruction runs after the handler returns) and the\n'
     ' * fetches repeated while a DMA holds the CPU (Halted): counted apart, neither native nor interpreted. */\n'
     'uint64_t rr_psx_unrun_count = 0;\n'
     '/* An instruction runs when no interrupt is pending, and a COP2 one (the GTE) even when one is: the dispatch table\n'
     ' * maps COP2 | 0x80 to COP2, the interrupt is taken at the next instruction. */\n'
     '#define RR_PSX_RUNS(word) (!IPCache || ((word) >> 26) == 0x12)\n'
     '/* The calls of the BIOS vectors (A0h, B0h) as the CPU runs them, with the pending load (an argument loaded in the\n'
     ' * call\'s delay slot): the --tty of a test run. NULL (the default): nothing is called. The native steps call it at\n'
     ' * these two addresses (retrorecomp/psx_native.py), the interpreter here. */\n'
     'void (*rr_psx_bios_hook)(uint32_t pc, uint32_t ld_which, uint32_t ld_value) = NULL;\n'
     '#define RR_PSX_BIOS_VECTOR \\\n'
     '   if (MDFN_UNLIKELY(rr_psx_bios_hook != NULL) && RR_PSX_RUNS(instr) && (PC & 0x1FFFFFEFu) == 0xA0u) \\\n'
     '    rr_psx_bios_hook(PC, LDWhich, LDValue);\n'
     '#ifdef RR_PSX_OBSERVE\n'
     'void rr_psx_observe(uint32_t pc, uint32_t instr);\n'
     '#define RR_PSX_OBSERVE_STEP { if (RR_PSX_RUNS(instr)) rr_psx_observe(PC, instr); RR_PSX_BIOS_VECTOR }\n'
     '#elif defined(RR_PSX_NATIVE)\n'
     'void rr_psx_fallback(uint32_t pc, uint32_t instr);\n'
     '#define RR_PSX_OBSERVE_STEP { if (RR_PSX_RUNS(instr)) rr_psx_fallback(PC, instr); RR_PSX_BIOS_VECTOR }\n'
     '#else\n'
     '#define RR_PSX_OBSERVE_STEP { RR_PSX_BIOS_VECTOR }\n'
     '#endif\n'
     '#ifdef RR_PSX_NATIVE\n'
     '/* The step of each address of main RAM and the BIOS (filled by the game\'s native step table at start-up). */\n'
     'RrPsxStep rr_psx_ram_steps[0x200000 >> 2];\n'
     'RrPsxStep rr_psx_bios_steps[0x80000 >> 2];\n'
     'static INLINE RrPsxStep rr_psx_step_at(uint32_t pc)\n{\n'
     '   const uint32_t physical = pc & 0x1FFFFFFF;\n'
     '   if (physical < 0x200000)\n      return rr_psx_ram_steps[physical >> 2];\n'
     '   if (physical - 0x1FC00000 < 0x80000)\n      return rr_psx_bios_steps[(physical - 0x1FC00000) >> 2];\n'
     '   return NULL;\n}\n'
     '#define RR_PSX_STEP_HOOK \\\n'
     '   if (MDFN_LIKELY(RR_PSX_RUNS(instr))) \\\n'
     '   { \\\n'
     '    const RrPsxStep rr_step_ = rr_psx_step_at(PC); \\\n'
     '    if (rr_step_) \\\n'
     '    { \\\n'
     '     RrPsxRegs rr_regs_; \\\n'
     '     rr_regs_.timestamp = timestamp; rr_regs_.PC = PC; rr_regs_.new_PC = new_PC; \\\n'
     '     rr_regs_.LDWhich = LDWhich; rr_regs_.LDValue = LDValue; rr_regs_.instr = instr; \\\n'
     '     uint32_t rr_entry_ = PC; \\\n'
     '     int rr_fetched_ = rr_step_(&rr_regs_); \\\n'
     '     /* A step that went on to a word it does not hold (code of another run at that address) hands it to the step \\\n'
     '      * that holds it, entered with the word just fetched; one that made no progress hands it to the interpreter. */ \\\n'
     '     while (rr_fetched_ && rr_regs_.PC != rr_entry_) \\\n'
     '     { \\\n'
     '      const RrPsxStep rr_next_ = rr_psx_step_at(rr_regs_.PC); \\\n'
     '      if (!rr_next_) \\\n'
     '       break; \\\n'
     '      rr_entry_ = rr_regs_.PC; \\\n'
     '      rr_fetched_ = rr_next_(&rr_regs_); \\\n'
     '     } \\\n'
     '     timestamp = rr_regs_.timestamp; PC = rr_regs_.PC; new_PC = rr_regs_.new_PC; \\\n'
     '     LDWhich = rr_regs_.LDWhich; LDValue = rr_regs_.LDValue; instr = rr_regs_.instr; \\\n'
     '     if (!rr_fetched_) \\\n'
     '      goto SkipNPCStuff; \\\n'
     '     RR_PSX_OBSERVE_STEP \\\n'
     '     goto RrDecode; \\\n'
     '    } \\\n'
     '   } \\\n'
     '   RR_PSX_OBSERVE_STEP\n'
     '#else\n'
     '#define RR_PSX_STEP_HOOK RR_PSX_OBSERVE_STEP\n'
     '#endif\n'
     'static INLINE uint32_t ReadInstruction(int32_t *timestamp, uint32_t address)\n{\n   uint32_t instr;\n\n'
     '   ++rr_psx_fetched_count;\n'),
    ('mednafen/psx/cpu.c',
     '   instr = ReadInstruction(&timestamp, PC);\n',
     '   instr = ReadInstruction(&timestamp, PC);\n'
     '   /* Retro-Recomp modification (GPL-2.0, like this file): the native step of this address, if any. */\n'
     '   RR_PSX_STEP_HOOK\n'
     '#ifdef RR_PSX_NATIVE\n'
     '   RrDecode: ;\n'
     '#endif\n'),
    ('mednafen/psx/cpu.c',
     '\tinstr = ReadInstruction(&timestamp, PC); \\\n',
     '\tinstr = ReadInstruction(&timestamp, PC); \\\n'
     '\tRR_PSX_STEP_HOOK \\\n'),
    ('mednafen/psx/cpu.c',
     '    BEGIN_OPF(INTERRUPT)\n\tif(Halted)\n',
     '    BEGIN_OPF(INTERRUPT)\n'
     '\t/* Retro-Recomp modification (GPL-2.0, like this file): this fetch runs no instruction. */\n'
     '\t++rr_psx_unrun_count;\n'
     '\tif(Halted)\n'),
    # The native steps live in other files (retrorecomp/psx_native.py writes them in slices compiled side by side): each
    # slice compiles this file's head (RR_PSX_SHARD: its declarations and aliases, the CPU state shared rather than
    # defined), and calls the memory accessors, the exception entry and the instruction-cache miss of this file through
    # these functions (the same code, so the same cycles).
    ('mednafen/psx/cpu.c',
     'int32_t CPU_Run(PS_CPU *self, int32_t timestamp_in)\n{\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): what the game\'s native steps call. */\n'
     '#ifdef RR_PSX_NATIVE\n'
     'NO_INLINE uint8_t rr_psx_read_u8(int32_t *t, uint32_t a) { return ReadMemory_u8(t, a); }\n'
     'NO_INLINE uint16_t rr_psx_read_u16(int32_t *t, uint32_t a) { return ReadMemory_u16(t, a); }\n'
     'NO_INLINE uint32_t rr_psx_read_u32(int32_t *t, uint32_t a, bool ds24, bool lwc) '
     '{ return ReadMemory_u32(t, a, ds24, lwc); }\n'
     'NO_INLINE void rr_psx_write_u8(int32_t *t, uint32_t a, uint32_t v) { WriteMemory_u8(t, a, v); }\n'
     'NO_INLINE void rr_psx_write_u16(int32_t *t, uint32_t a, uint32_t v) { WriteMemory_u16(t, a, v); }\n'
     'NO_INLINE void rr_psx_write_u32(int32_t *t, uint32_t a, uint32_t v, bool ds24) { WriteMemory_u32(t, a, v, ds24); }\n'
     'NO_INLINE uint32_t rr_psx_fetch_missed(int32_t *t, uint32_t a) { return ReadInstruction(t, a); }\n'
     'NO_INLINE uint32_t rr_psx_exception(uint32_t code, uint32_t pc, uint32_t np, uint32_t instr) '
     '{ return CPU_Exception(code, pc, np, instr); }\n'
     'NO_INLINE void rr_psx_recalc_ipcache(void) { CPU_RecalcIPCache(); }\n'
     '#endif\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): the CPU state a game sees, for the per-frame trace (between two\n'
     ' * frames the interpreter\'s locals are written back): the 32 registers, LO, HI, the PC and the next one, the pending\n'
     ' * load, and SR, CAUSE and EPC. */\n'
     'void rr_psx_cpu_registers(uint32_t out[41])\n{\n'
     '   unsigned n;\n'
     '   for (n = 0; n < 34; n++)\n      out[n] = GPR[n];\n'
     '   out[34] = BACKED_PC; out[35] = BACKED_new_PC; out[36] = BACKED_LDWhich; out[37] = BACKED_LDValue;\n'
     '   out[38] = cpu_CP0.n.SR; out[39] = cpu_CP0.n.CAUSE; out[40] = cpu_CP0.n.EPC;\n}\n\n'
     'int32_t CPU_Run(PS_CPU *self, int32_t timestamp_in)\n{\n'),
    # The CPU state the steps share with the interpreter: defined here, declared in a slice of steps.
    ('mednafen/psx/cpu.c',
     '#include "../pgxp/pgxp_main.h"\nint pgxpMode;\n',
     '#include "../pgxp/pgxp_main.h"\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): declared only in a slice of native steps. */\n'
     '#ifdef RR_PSX_SHARD\nextern int pgxpMode;\n#else\nint pgxpMode;\n#endif\n'),
    ('mednafen/psx/cpu.c',
     'static PS_CPU            s_cpu;\nPS_CPU                  *PSX_CPU = &s_cpu;\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): shared with the native steps\' slices (RR_PSX_SHARD). */\n'
     '#ifdef RR_PSX_SHARD\n'
     '#define RR_PSX_SHARED extern\n'
     'extern PS_CPU s_cpu;\n'
     'extern PS_CPU *PSX_CPU;\n'
     '#else\n'
     '#define RR_PSX_SHARED\n'
     'PS_CPU                   s_cpu;\n'
     'PS_CPU                  *PSX_CPU = &s_cpu;\n'
     '#endif\n'),
    ('mednafen/psx/cpu.c',
     'int32_t                  cpu_next_event_ts;\n'
     'static uint32_t          cpu_IPCache;\n'
     'static uint32_t          cpu_BIU;\n'
     'static bool              cpu_Halted;\n'
     '/* Timestamp at the interpreter\'s last event check (see CPU_LastEventCheckTS). */\n'
     'static int32_t           cpu_last_check_ts;\n'
     'static CPU_CP0           cpu_CP0;\n',
     'RR_PSX_SHARED int32_t    cpu_next_event_ts;\n'
     'RR_PSX_SHARED uint32_t   cpu_IPCache;\n'
     'RR_PSX_SHARED uint32_t   cpu_BIU;\n'
     'RR_PSX_SHARED bool       cpu_Halted;\n'
     '/* Timestamp at the interpreter\'s last event check (see CPU_LastEventCheckTS). */\n'
     'RR_PSX_SHARED int32_t    cpu_last_check_ts;\n'
     'RR_PSX_SHARED CPU_CP0    cpu_CP0;\n'),
    # A slice of native steps stops after the head (the declarations, aliases and constants) and goes on with its own file.
    ('mednafen/psx/cpu.c',
     'typedef CPU_ICache __ICache;\n',
     'typedef CPU_ICache __ICache;\n\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): a native step and the registers the interpreter lends it.\n'
     ' * It returns 0 when it stopped before a fetch (the loop goes on at its head), 1 when it fetched an instruction it\n'
     ' * does not hold (regs->instr), which the interpreter decodes. */\n'
     'typedef struct RrPsxRegs { int32_t timestamp; uint32_t PC, new_PC, LDWhich, LDValue, instr; } RrPsxRegs;\n'
     'typedef int (*RrPsxStep)(RrPsxRegs *regs);\n'
     '#ifdef RR_PSX_SHARD\n'
     '#include "rr_psx_shard.h"\n'
     '#else\n'),
    ('mednafen/psx/cpu.c',
     '   return cpu_last_check_ts;\n}\n',
     '   return cpu_last_check_ts;\n}\n'
     '#endif /* Retro-Recomp modification: RR_PSX_SHARD */\n'),
    # The DualShock's Analog button. libretro has no id for it, so the session sets it here and the pad's third byte carries
    # it (the byte Beetle's DualShock reads it from). rr_psx_input_buttons reads back what the pad gives the console (the
    # PlayStation button bits, the Analog button as bit 16): the game's input check.
    ('input.c',
     'void input_update(bool libretro_supports_bitmasks, retro_input_state_t input_state_cb )\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the Analog button of each pad, and the pad as the console\n'
     ' * reads it (for the input check of the game). */\n'
     'int rr_psx_analog_held[MAX_CONTROLLERS];\n'
     'uint32_t rr_psx_input_buttons(unsigned player)\n{\n'
     '   if (player >= MAX_CONTROLLERS)\n      return 0;\n'
     '   return input_data[player].buttons | ((uint32_t)(input_data[player].u8[2] & 1) << 16);\n}\n\n'
     '/* A light gun as the console reads it (the input check): its buttons byte and its position in GPU units. */\n'
     'unsigned rr_psx_input_gun(unsigned player, int *x, int *y)\n{\n'
     '   if (player >= MAX_CONTROLLERS)\n      return 0;\n'
     '   if (x)\n      *x = (int16_t)input_data[player].gun_pos[0];\n'
     '   if (y)\n      *y = (int16_t)input_data[player].gun_pos[1];\n'
     '   return input_data[player].u8[4];\n}\n\n'
     'void input_update(bool libretro_supports_bitmasks, retro_input_state_t input_state_cb )\n'),
    ('input.c',
     '            break;\n\n         case RETRO_DEVICE_PS_GUNCON:\n',
     '            /* Retro-Recomp modification (GPL-2.0, like this file): the Analog button. */\n'
     '            p_input->u8[ 2 ] = rr_psx_analog_held[ iplayer ] ? 1 : 0;\n'
     '            break;\n\n         case RETRO_DEVICE_PS_GUNCON:\n'),
    # The aim of a light gun over the picture's own window (gpu.c, rr_psx_gun_window below), no longer a fixed one.
    ('input.c',
     'static void input_handle_lightgun( INPUT_DATA *p_input, int iplayer, retro_input_state_t input_state_cb )\n',
     'void rr_psx_gun_window(int *x, int *w, int *y, int *h);   /* Retro-Recomp: mednafen/psx/gpu.c */\n\n'
     'static void input_handle_lightgun( INPUT_DATA *p_input, int iplayer, retro_input_state_t input_state_cb )\n'),
    ('input.c',
     '      const int scale_x = (crop_overscan ? 2560 : 2800);\n      const int scale_y = (content_is_pal ? 288 : 240);\n\n'
     '      shot_type = 0x1; /*  on-screen shot */\n',
     '      /* Retro-Recomp modification (GPL-2.0, like this file): the picture\'s own window (see retrorecomp/psx_beetle.py). */\n'
     '      int window_x, scale_x, window_y, scale_y;\n'
     '      rr_psx_gun_window(&window_x, &scale_x, &window_y, &scale_y);\n\n'
     '      shot_type = 0x1; /*  on-screen shot */\n'),
    ('input.c',
     '      gun_x = (( ( gun_x_raw + 0x7fff ) * scale_x ) / (0x7fff << 1)) + (crop_overscan ? 120 : 0);\n'
     '      gun_y = ( ( gun_y_raw + 0x7fff ) * scale_y ) / (0x7fff << 1) + (content_is_pal ? 4 : 0);\n   }\n\n   /*  position */\n'
     '   p_input->gun_pos[ 0 ] = gun_x;\n',
     '      gun_x = (( ( gun_x_raw + 0x7fff ) * scale_x ) / (0x7fff << 1)) + window_x;\n'
     '      gun_y = ( ( gun_y_raw + 0x7fff ) * scale_y ) / (0x7fff << 1) + window_y;\n   }\n\n   /*  position */\n'
     '   p_input->gun_pos[ 0 ] = gun_x;\n'),
    # With the mode toggle enabled (the session's choice: a DualShock powers on in digital mode, as the console's pad does),
    # Beetle switches the mode on a button combination only; the Analog button switches it too, as on the real pad.
    ('mednafen/psx/frontio.c',
     '            self->combo_anatoggle_counter = -1;\n      }  \n      else\n',
     '            self->combo_anatoggle_counter = -1;\n'
     '         /* Retro-Recomp modification (GPL-2.0, like this file): the Analog button also switches the mode. */\n'
     '         if(self->cur_ana_button_state && (self->cur_ana_button_state != self->prev_ana_button_state))\n'
     '            need_mode_toggle = true;\n'
     '      }  \n      else\n'),
    # The mode of a DualShock, for the game's input check (a pad in analog mode at power-on is what made Tomba! deaf to the
    # d-pad).
    ('mednafen/psx/frontio.c',
     'static void InputDevice_DualShock_CheckManualAnaModeChange(InputDevice *self_)\n{\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): 1, the pad of `port` is a DualShock in analog mode; 0, in digital\n'
     ' * mode; -1, another device. */\n'
     'int rr_psx_dualshock_analog(unsigned port)\n{\n'
     '   extern struct FrontIO *PSX_FIO;\n'
     '   InputDevice *dev;\n'
     '   if (!PSX_FIO || port >= 8)\n      return -1;\n'
     '   dev = PSX_FIO->Devices[port];\n'
     '   if (!dev || dev->vt->UpdateInput != InputDevice_DualShock_UpdateInput)\n      return -1;\n'
     '   return ((InputDevice_DualShock *)dev)->analog_mode ? 1 : 0;\n}\n\n'
     'static void InputDevice_DualShock_CheckManualAnaModeChange(InputDevice *self_)\n{\n'),
    # What the next picture builds on and the machine's state does not hold: whether the last picture was interlaced, the
    # deinterlacer's memory and the frame surface (weave reads the previous field's rows from it). The game's quick states
    # carry it, so the first picture after F9 on an interlaced screen is the one the uninterrupted run showed (Tobal No. 1).
    ('libretro.c',
     'size_t retro_serialize_size(void)\n{\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the picture state of the next frame, for the game\'s quick\n'
     ' * states: a 16-byte head (interlaced, the deinterlacer\'s validity, height and column), then the frame surface. */\n'
     'size_t rr_psx_display_size(void)\n{\n'
     '   return 16 + (surf ? (size_t)surf->pitchinpix * (size_t)surf->h * 4 : 0);\n}\n\n'
     'size_t rr_psx_display_save(uint8_t *out, size_t capacity)\n{\n'
     '   const size_t n = rr_psx_display_size();\n'
     '   uint32_t head[4];\n'
     '   if (!out || capacity < n)\n      return 0;\n'
     '   head[0] = (PrevInterlaced ? 1u : 0u) | (deint.StateValid ? 2u : 0u);\n'
     '   head[1] = (uint32_t)deint.PrevDRect_h;\n'
     '   head[2] = (uint32_t)deint.PrevDRect_x;\n'
     '   head[3] = surf ? (uint32_t)surf->h : 0;\n'
     '   memcpy(out, head, 16);\n'
     '   if (surf)\n      memcpy(out + 16, surf->pixels, n - 16);\n'
     '   return n;\n}\n\n'
     'bool rr_psx_display_load(const uint8_t *in, size_t size)\n{\n'
     '   uint32_t head[4];\n'
     '   if (!in || size != rr_psx_display_size())\n      return false;\n'
     '   memcpy(head, in, 16);\n'
     '   PrevInterlaced    = (head[0] & 1u) != 0;\n'
     '   deint.StateValid  = (head[0] & 2u) != 0;\n'
     '   deint.PrevDRect_h = (int32_t)head[1];\n'
     '   deint.PrevDRect_x = (int32_t)head[2];\n'
     '   if (surf)\n   {\n'
     '      memcpy(surf->pixels, in + 16, size - 16);\n'
     '      GPU_InvalidateScanoutCache();\n'
     '   }\n'
     '   return true;\n}\n\n'
     'size_t retro_serialize_size(void)\n{\n'),
    # The EBOOT reader (CDAccess_PBP.c) is not compiled, so the disc count it keeps is defined here, at 0 (no EBOOT).
    ('libretro.c',
     'extern int PBP_DiscCount;\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the EBOOT reader is not compiled; no disc comes from it. */\n'
     'int PBP_DiscCount = 0;\n'),
    # A display that wraps past the end of VRAM reads, before the wrap, rows the game's picture does not use. Tobal No. 1 in
    # combat starts at y=493 and draws in y=12..463, so its top two picture rows are VRAM rows 510 and 511, whatever is stored
    # there, in the top overscan: coloured noise on a screen that shows every line. Such a row is shown black, at its place
    # (the picture keeps its size and nothing is cropped), and only when the display wraps, the row comes before the wrap and
    # the row lies outside the game's drawing area: a polygon of that frame cannot have touched it. The machine is untouched
    # (VRAM, timing, the sound): this changes the picture handed to the frontend, in the reference and the game alike.
    ('mednafen/psx/gpu.c',
     'static GPU_ScanoutCacheEntry scanout_cache[GPU_DEST_LINE_MAX];\n',
     'static GPU_ScanoutCacheEntry scanout_cache[GPU_DEST_LINE_MAX];\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): the scanline shown on the first row of the picture. */\n'
     'static int32_t rr_psx_first_visible_line;\n'),
    # A light gun's aim is a place in the picture shown: Beetle scales it over a fixed window (2,560 clocks by 240 lines from line 16), but
    # with the dynamic crop, our default, the picture follows the game's own display range. Die Hard Trilogy (USA) starts 8 lines lower and
    # 40 clocks later: its shots landed beside the aim. The picture's own window is asked for instead (input.c below), from the
    # GPU's registers alone, so a quick state or a match gives the same aim.
    ('mednafen/psx/gpu.c',
     'void GPU_FlushDeferredScanout(MDFN_Surface *target)\n{\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the picture as a light gun aims at it: its start after clock 488\n'
     ' * and its width in GPU clocks, its first line counted from line 16 and its lines (GPU_Update\'s own crop). */\n'
     'void rr_psx_gun_window(int *x, int *w, int *y, int *h)\n{\n'
     '   const int      full  = GPU.HardwarePALType ? 288 : 240;\n'
     '   const uint32_t win   = rhi_common_crop_window(crop_overscan, (int32_t)GPU.HorizStart, (int32_t)GPU.HorizEnd);\n'
     '   int            first = (int)GPU.VertStart;\n'
     '   int            lines = (int)GPU.VertEnd - first - (full - 1 - (int)GPU.LineVisLast) - (int)GPU.LineVisFirst;\n\n'
     '   if (crop_overscan != 2 || lines <= 0 || lines > full)\n   {\n'
     '      first = GPU.HardwarePALType ? 20 : 16;\n'
     '      lines = (int)GPU.LineVisLast + 1 - (int)GPU.LineVisFirst;\n   }\n'
     '   *x = crop_overscan ? RHI_CROP_WIN_START(win) - 488 : 0;\n'
     '   *w = crop_overscan ? RHI_CROP_WIN_WIDTH(win) : 2800;\n'
     '   *y = (int)GPU.LineVisFirst + first - 16;\n'
     '   *h = lines;\n}\n\n'
     'void GPU_FlushDeferredScanout(MDFN_Surface *target)\n{\n'),
    ('mednafen/psx/gpu.c',
     '               /* One crop window for the whole frame */\n               if (GPU.scanline == FirstVisibleLine)\n',
     '               rr_psx_first_visible_line = (int32_t)FirstVisibleLine;\n\n'
     '               /* One crop window for the whole frame */\n               if (GPU.scanline == FirstVisibleLine)\n'),
    # A light gun with the graphics card's renderer (13 December 2026: Arthur's Maximum Force, every shot ignored). The GunCon and the
    # Justifier read how bright the console's own line is under their aim; Beetle hands them the software renderer's line only (« pixels is
    # always NULL outside the SW renderer »), so no gun game could hit anything with the card, our default. The software copy of VRAM is kept
    # current beside the card (the session's software_fb option): the line a gun reads is scanned out of it, so the gun sees what it sees
    # with the CPU renderer, and the machine stays the same with both. Lines no gun reads cost one test, and a game without a gun none.
    # The CPU renderer passes no line either in a 480-line picture drawn whole (our deinterlacer setting): the same copy serves it, so a
    # gun works there too and both renderers stay one machine (the read of 13 December 2026).
    ('mednafen/psx/gpu.c',
     '               dmw_width = dmw;\n               pix_clock_offset = (488 - 146) / DotClockRatios[dmc];\n',
     '               /* Retro-Recomp modification (GPL-2.0, like this file): the line a light gun reads, from the software copy of\n'
     '                * VRAM, when no drawn line is at hand: a hardware renderer, or a 480-line picture drawn whole (see\n'
     '                * retrorecomp/psx_beetle.py). */\n'
     '               if (   !dest && GPU.upscale_shift <= 3\n'
     '                   && FrontIO_LineNeedsPixels(PSX_FIO, GPU.scanline == 0))\n'
     '               {\n'
     '                  static uint32_t rr_gun_line[1024 << 3];\n'
     '                  const unsigned  us  = GPU.upscale_shift;\n'
     '                  MDFN_Surface    row = {0};\n\n'
     '                  if (GPU.role == GPU_ROLE_FRONT)\n'
     '                     gpu_thread_drain();\n'
     '                  row.w = 1024 << us;\n'
     '                  ScanoutRow(&row, rr_gun_line, (GPU.DisplayMode & DISP_RGB24) != 0,\n'
     '                        GPU.vram + ((size_t)GPU.DisplayFB_CurLineYReadout << (10 + 2 * us)),\n'
     '                        dx_start << us, dx_end << us, (uint32_t)dmw << us, fb_x << us, us, 1u << us, false);\n'
     '                  dest = rr_gun_line;\n'
     '               }\n\n'
     '               dmw_width = dmw;\n'
     '               /* Retro-Recomp modification (GPL-2.0, like this file): where the beam is. The dynamic crop moves the picture to the\n'
     '                * start of the crop window; a gun reports the beam of the console, which draws it at GPU.HorizStart. */\n'
     '               pix_clock_offset = (488 - 146 + ((crop_overscan == 2 && GPU.HorizStart < 938)\n'
     '                     ? (int32_t)GPU.HorizStart - RHI_CROP_WIN_START(GPU.crop_window) : 0)) / (int32_t)DotClockRatios[dmc];\n'),
    ('mednafen/psx/gpu.c',
     'void GPU_FlushDeferredScanout(MDFN_Surface *target)\n{\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the rows a display wrapping past the end of VRAM reads before the\n'
     ' * wrap and the game\'s drawing area leaves out are shown black, at their place (see retrorecomp/psx_beetle.py). A 24-bit\n'
     ' * picture (a film, loaded rather than drawn) is left alone. A row of a bobbed picture holds one of two VRAM rows. */\n'
     'static INLINE bool rr_psx_row_undrawn(int32_t y)\n{\n'
     '   y &= 0x1FF;\n'
     '   return y < GPU.ClipY0 || y > GPU.ClipY1;\n}\n\n'
     'void GPU_BlankUndrawnRows(uint32_t *pixels, size_t pitch, unsigned width, unsigned height, bool bob)\n{\n'
     '   const unsigned s    = GPU.upscale_shift;\n'
     '   const bool     full = (GPU.DisplayMode & 0x24) == 0x24;\n'
     '   const int32_t  step = (full && bob) ? 2 : 1;\n'
     '   const int32_t  rows = (int32_t)(height >> s);\n'
     '   int32_t        y, row;\n\n'
     '   if (   GPU.DisplayOff || (GPU.DisplayMode & DISP_RGB24)\n'
     '       || ((GPU.DisplayMode & DISP_INTERLACED) && !full)\n'
     '       || (int32_t)GPU.DisplayFB_YStart + (((int32_t)GPU.VertEnd - (int32_t)GPU.VertStart) << full) <= 512)\n'
     '      return;\n'
     '   y = (int32_t)GPU.DisplayFB_YStart + ((rr_psx_first_visible_line - (int32_t)GPU.VertStart) << full);\n'
     '   for (row = 0; row < rows && y < 512; row++, y += step)\n'
     '   {\n'
     '      unsigned i;\n'
     '      if (y < 0 || !rr_psx_row_undrawn(y) || (step == 2 && !rr_psx_row_undrawn(y + 1)))\n'
     '         continue;\n'
     '      for (i = 0; i < (1u << s); i++)\n'
     '         memset((uint8_t *)pixels + (((size_t)row << s) + i) * pitch, 0, (size_t)width * sizeof(uint32_t));\n'
     '   }\n}\n\n'
     'void GPU_FlushDeferredScanout(MDFN_Surface *target)\n{\n'),
    ('libretro.c',
     'static const uint32_t *flush_deferred_scanout(unsigned x0, unsigned w,\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): gpu.c, the rows a wrapping display reads and the game cannot draw. */\n'
     'void GPU_BlankUndrawnRows(uint32_t *pixels, size_t pitch, unsigned width, unsigned height, bool bob);\n\n'
     'static const uint32_t *flush_deferred_scanout(unsigned x0, unsigned w,\n'),
    ('libretro.c',
     '      if (     pix\n            && (GPU_get_display_possibly_dirty()\n',
     '      if (pix)\n'
     '         GPU_BlankUndrawnRows((uint32_t *)pix, pitch, width, height, Deinterlacer_GetType(&deint) == DEINT_BOB);\n\n'
     '      if (     pix\n            && (GPU_get_display_possibly_dirty()\n'),
    # The sound RAM, read by the multiplayer digest (psx_session.c, rr_psx_digest): Beetle keeps it static in this file.
    ('mednafen/psx/spu.c',
     'static uint16_t SPURAM[524288 / sizeof(uint16_t)];\n',
     'static uint16_t SPURAM[524288 / sizeof(uint16_t)];\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): the sound RAM, read for the multiplayer digest. */\n'
     'const uint16_t *rr_psx_spu_ram(void) { return SPURAM; }\n'),
    # SWC2 with the GTE disabled (COP2 off in the status register) raises Coprocessor Unusable, as on the console and as Beetle's own
    # LWC2, MFC2 and the GTE commands do; Beetle stored the word (ps1-tests cpu/cop 19 of 19 with it, .build/test-roms, 4 December 2026).
    ('mednafen/psx/cpu.c',
     '    BEGIN_OPF(SWC2)\n        ITYPE;\n\tconst uint32_t address = GPR[rs] + immediate;\n\n\tif(MDFN_UNLIKELY(address & 0x3))\n',
     '    BEGIN_OPF(SWC2)\n        ITYPE;\n\tconst uint32_t address = GPR[rs] + immediate;\n\n'
     '\t/* Retro-Recomp modification (GPL-2.0, like this file): SWC2 with COP2 disabled (see retrorecomp/psx_beetle.py). */\n'
     '\tif(MDFN_UNLIKELY(!(CP0.SR & (1U << (28 + 2)))))\n\t{\n\t new_PC = CPU_Exception(EXCEPTION_COPU, PC, new_PC, instr);\n\t}\n'
     '\telse if(MDFN_UNLIKELY(address & 0x3))\n'),
    # With « allow texture disable » (GP1 09h) off, a GP0(E1h) write clears GPUSTAT bit 15, as on the console; Beetle left it as it was
    # (ps1-tests gpu/gp0-e1 12 of 12 with it, .build/test-roms, 4 December 2026).
    ('mednafen/psx/gpu.c',
     '   SetTPage(g, cmdw);\n\n   g->SpriteFlip = (cmdw & 0x3000);\n',
     '   SetTPage(g, cmdw);\n\n'
     '   /* Retro-Recomp modification (GPL-2.0, like this file): E1h clears texture disable when it may not change. */\n'
     '   if(!g->TexDisableAllowChange && g->TexDisable)\n   {\n      g->TexDisable = false;\n      InvalidateTexCache(g);\n   }\n\n'
     '   g->SpriteFlip = (cmdw & 0x3000);\n'),
    # A DMA channel moves nothing while its enable bit in DPCR is off: the transfer stays pending, as on the console; Beetle ran it
    # (ps1-tests dma/dpcr 15 of 15 with it, .build/test-roms, 4 December 2026).
    ('mednafen/psx/dma.c',
     'static INLINE bool ChCan(const unsigned ch, const uint32_t CRModeCache)\n{\n',
     'static INLINE bool ChCan(const unsigned ch, const uint32_t CRModeCache)\n{\n'
     '   /* Retro-Recomp modification (GPL-2.0, like this file): a channel runs only while DPCR enables it. */\n'
     '   if(!(DMAControl & (8U << (ch * 4))))\n      return false;\n\n'),
    # Every command the CD controller starts is told to the session (psx_session.c, the automatic disc change): a hook, NULL until the
    # session sets it, so a program built from this tree without the session links and runs as before.
    ('mednafen/psx/cdc.c',
     'static const CDC_CTEntry Commands[0x20] =\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): each command started, for the host (see retrorecomp/psx_beetle.py). */\n'
     'void (*rr_psx_cd_hook)(unsigned command) = NULL;\n'
     'static const CDC_CTEntry Commands[0x20] =\n'),
    ('mednafen/psx/cdc.c',
     '                        const CDC_CTEntry *command = &Commands[cdc->PendingCommand];\n'
     '                        next_time = command->func(cdc, cdc->ArgsReceiveIn, cdc->ArgsReceiveBuf);\n',
     '                        const CDC_CTEntry *command = &Commands[cdc->PendingCommand];\n'
     '                        if (rr_psx_cd_hook)\n'
     '                           rr_psx_cd_hook(cdc->PendingCommand);\n'
     '                        next_time = command->func(cdc, cdc->ArgsReceiveIn, cdc->ArgsReceiveBuf);\n'),
]


def adaptation_digest() -> str:
    """What the prepared tree depends on besides the pin: the file lists and the replacements."""
    value = hashlib.sha256(b'psx-beetle-adaptation\0' + str(FORMAT).encode() + b'\0' + BEETLE_REV.encode())
    for part in (SOURCES, FOLDERS, FILES, EXCLUDED, DEFINES, INCLUDES):
        value.update(b'\0' + '\n'.join(part).encode())
    value.update(b'\0' + VULKAN_HEADERS_REV.encode() + b'\0' + '\n'.join(VULKAN_HEADERS + VULKAN_HEADER_FOLDERS).encode())
    for name in OWN_SOURCES:
        value.update(b'\0' + name.encode() + b'\0' + (OWN / name).read_bytes())
    for rel, old, new in REPLACEMENTS:
        value.update(b'\0' + rel.encode() + b'\0' + old.encode() + b'\0' + new.encode())
    return value.hexdigest()


@serialized_setup
def source(emit=print) -> Path:
    """The pinned Beetle PSX checkout under `.deps` (cloned when missing, brought to the pin when clean at another, refused when edited). Shared by every disc:
    the shared setup gate keeps two conversions, threads or processes, from cloning it at once."""
    from .conversion_common import pinned_checkout
    from .core import run
    target = ROOT / '.deps' / 'beetle-psx'

    def git(*arguments, **options):
        return run(['git', '-C', target, *arguments], **options)

    def clone():
        emit('PlayStation: fetching Beetle PSX at its pinned revision.')
        run(['git', 'clone', '--no-hardlinks', '--filter=blob:none', '--no-checkout', BEETLE_REPOSITORY, target])
        git('checkout', '--detach', BEETLE_REV)

    pinned_checkout(target, BEETLE_REV, git, present=target.exists(), clone=clone, upstream='Beetle PSX', name='PlayStation',
                    emit=emit,
                    dirty=lambda: ValueError('Beetle PSX sources changed; the converter prepares a copy.'))
    return target


@serialized_setup
def vulkan_headers_source(emit=print) -> Path:
    """The pinned Vulkan-Headers checkout under `.deps` (cloned when missing, brought to the pin when clean at another, refused when edited)."""
    from .conversion_common import pinned_checkout
    from .core import run
    target = ROOT / '.deps' / 'vulkan-headers'

    def git(*arguments, **options):
        return run(['git', '-C', target, *arguments], **options)

    def clone():
        emit('PlayStation: fetching the Vulkan headers at their pinned revision.')
        run(['git', 'clone', '--no-hardlinks', '--filter=blob:none', '--no-checkout', VULKAN_HEADERS_REPOSITORY, target])
        git('checkout', '--detach', VULKAN_HEADERS_REV)

    pinned_checkout(target, VULKAN_HEADERS_REV, git, present=target.exists(), clone=clone, upstream='the Vulkan headers',
                    name='PlayStation', emit=emit,
                    dirty=lambda: ValueError('Vulkan headers changed; the converter takes them as pinned.'))
    return target


def adapt(checkout: Path, target: Path, headers: Path | None = None) -> Path:
    """Copy what the game compiles to `target/beetle` and apply the replacements; returns that folder. Done once per adaptation
    digest (a `ready.json` beside it). `headers`: the Vulkan-Headers checkout (default: the pinned one under `.deps`)."""
    ready = target / 'ready.json'
    digest = adaptation_digest()
    tree = target / 'beetle'
    try:
        if json.loads(ready.read_text(encoding='utf-8')).get('adaptation') == digest and tree.is_dir():
            return tree
    except (OSError, ValueError):
        pass
    if tree.exists():
        shutil.rmtree(tree)
    for folder in FOLDERS:
        shutil.copytree(checkout / folder, tree / folder)
    for rel in (*SOURCES, *FILES):
        destination = tree / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkout / rel, destination)
    for rel in EXCLUDED:
        (tree / rel).unlink(missing_ok=True)
    headers = headers or vulkan_headers_source()
    for rel in VULKAN_HEADERS:
        destination = tree / 'khronos' / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(headers / rel, destination)
    for folder in VULKAN_HEADER_FOLDERS:
        shutil.copytree(headers / folder, tree / 'khronos' / folder)
    for name in OWN_SOURCES:
        destination = tree / 'rr' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OWN / name, destination)
    for rel, old, new in REPLACEMENTS:
        path = tree / rel
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'Beetle PSX {rel}: the pinned text was not found exactly once.')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
    (tree / 'rr_sources.cmake').write_text(
        'set(RR_BEETLE_SOURCES\n' + ''.join(f'    "${{RR_BEETLE_TREE}}/{rel}"\n' for rel in SOURCES)
        + ''.join(f'    "${{RR_BEETLE_TREE}}/rr/{name}"\n' for name in OWN_SOURCES) + ')\n'
        'set(RR_BEETLE_DEFINES ' + ' '.join(DEFINES) + ')\n'
        'set(RR_BEETLE_INCLUDES\n' + ''.join(f'    "${{RR_BEETLE_TREE}}/{rel}"\n' for rel in INCLUDES) + ')\n',
        encoding='utf-8', newline='\n')
    ready.write_text(json.dumps({'revision': BEETLE_REV, 'adaptation': digest, 'replacements': len(REPLACEMENTS)}) + '\n',
                     encoding='utf-8')
    return tree
