"""Hatari at its pin, adapted for Retro-Recomp at build time (MIT script; the files it changes stay GPL-2.0, like Hatari).

The Atari ST machine is Hatari (Thomas Huth and the Hatari team, GPL-2.0-or-later, effectively GPL-2.0-only in a build that
holds its CPU core: three WinUAE headers say "version 2" only; licenses/hatari.md). Its CPU is WinUAE's cycle-exact 68000. The
converter clones Hatari at the pinned revision into the workspace's `.deps`, copies the tree (without its git folder, its
documentation, tests and tools) into a build folder and applies the replacements below. Each one must find its pinned text exactly
once, so an upstream change fails loudly instead of building something else. Our changes to Hatari's files are GPL-2.0 too.

Hatari is built as its own CMake project (its build files name `CMAKE_SOURCE_DIR` and `CMAKE_BINARY_DIR`, so it cannot be a
subdirectory of ours) with its libretro frontend (`src/retro`, no SDL) and none of its optional libraries: no capsimg (its licence
forbids any commercial use and is not free software, so it never enters an export), no zlib, PNG, readline, Capstone or PortMidi.
IPF disks are read by Hatari's own reader (`src/floppies/ipf_dsk.c`, BSD-3-Clause, from MAME).

What the replacements do: build the libretro core as a static library that the player links (instead of a loadable module).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .atarist_hatari_rollback import ROLLBACK_REPLACEMENTS
from .paths import ROOT

HATARI_REPOSITORY = 'https://github.com/hatari/hatari.git'
HATARI_REV = '36a8acf02bb3f08749d1a4db165f85328e60793b'
FORMAT = 1

# The parts of the checkout the build needs (the top-level CMakeLists, its modules and the sources); the rest (documentation,
# tests, tools, the Python UI, icons) is left out, and so are their `add_subdirectory` lines.
COPIED = ('CMakeLists.txt', 'cmake', 'src', 'gpl.txt', 'readme.txt')

# The detector of the games that depend on the MFP's timer D as TOS leaves it (docs/ATARI_ST.md, known limits). Observation only: it
# changes nothing of the machine. "Outside the TOS" is Hatari's own test of its timer D option (the pc is not in the TOS image).
# A: the code reads TDDR; B: it leaves timer D's interrupt enabled and unmasked (IERB and IMRB bit 4, after a write of either)
# without ever having written TDDR or started timer D itself; C: it writes TCDCR with timer D's bits not zero before any write of
# TDDR; D: it reads TCDCR (counted, never a sign alone). The first frame and pc of each are kept.
TIMER_D_DETECTOR = (
    '\n/* Retro-Recomp modification (GPL-2.0, like this file): the signs that code outside the TOS depends on timer D as the TOS\n'
    ' * left it (retrorecomp/atarist_hatari.py). Observation only: nothing here changes the machine. */\n'
    'enum { RR_TD_TDDR_READ , RR_TD_TCDCR_READ , RR_TD_TDDR_WRITE , RR_TD_TCDCR_WRITE , RR_TD_ENABLE_WRITE };\n'
    'unsigned long long rr_timer_d_frame;\t\t\t/* the session\'s frame, set before it runs */\n'
    'unsigned long long rr_timer_d_sign_count[4] , rr_timer_d_sign_frame[4];\t/* A, B, C, D */\n'
    'uint32_t rr_timer_d_sign_pc[4];\n'
    'static int rr_td_wrote_tddr , rr_td_started_d;\n\n'
    'static void rr_timer_d_sign ( int sign , uint32_t pc )\n{\n'
    '\tif ( rr_timer_d_sign_count[sign]++ == 0 )\n\t{\n\t\trr_timer_d_sign_frame[sign] = rr_timer_d_frame;\n'
    '\t\trr_timer_d_sign_pc[sign] = pc;\n\t}\n}\n\n'
    'static void rr_timer_d_note ( int kind , int value )\n{\n'
    '\tuint32_t pc = M68000_GetPC();\n\n'
    '\tif ( IoAccessCurrentAddress >= 0xfffa80 || ( pc >= TosAddress && pc <= TosAddress + TosSize ) )\n\t\treturn;\n'
    '\tswitch ( kind )\n\t{\n'
    '\t case RR_TD_TDDR_READ:\trr_timer_d_sign ( 0 , pc );\tbreak;\n'
    '\t case RR_TD_TCDCR_READ:\trr_timer_d_sign ( 3 , pc );\tbreak;\n'
    '\t case RR_TD_TDDR_WRITE:\trr_td_wrote_tddr = 1;\tbreak;\n'
    '\t case RR_TD_TCDCR_WRITE:\n'
    '\t\tif ( value & 0x07 )\n\t\t{\n\t\t\tif ( !rr_td_wrote_tddr && !rr_td_started_d )\n\t\t\t\trr_timer_d_sign ( 2 , pc );\n'
    '\t\t\trr_td_started_d = 1;\n\t\t}\n\t\tbreak;\n'
    '\t case RR_TD_ENABLE_WRITE:\n'
    '\t\tif ( ( pMFP_Main->IERB & pMFP_Main->IMRB & 0x10 ) && !rr_td_wrote_tddr && !rr_td_started_d )\n\t\t\trr_timer_d_sign ( 1 , pc );\n'
    '\t\tbreak;\n\t}\n}\n')

REPLACEMENTS = [
    # Retro-Recomp modifications (GPL-2.0, like this file): only the sources are built; the documentation, tests, Python UI and
    # shared icons are not copied.
    # A compiler that makes __DATE__ and __TIME__ an error (Retro-Anvil's clang on Linux) stopped on Hatari's build stamps: there they stay
    # warnings (the Amiga's build does the same for vAmiga, GitHub issue 22).
    ('CMakeLists.txt', 'add_subdirectory(src)\nadd_subdirectory(doc)\n',
     '# Retro-Recomp modification (GPL-2.0, like this file): the build stamps are not errors.\n'
     'if(NOT MSVC)\n\tadd_compile_options(-Wno-error=date-time)\nendif()\nadd_subdirectory(src)\n'),
    ('CMakeLists.txt', 'if(NOT CMAKE_CROSSCOMPILING)\n\tadd_subdirectory(tests)\nendif(NOT CMAKE_CROSSCOMPILING)\n', ''),
    ('CMakeLists.txt', '\t\tadd_subdirectory(python-ui)\n', ''),
    ('CMakeLists.txt', 'if(UNIX AND NOT ENABLE_OSX_BUNDLE)\n\tadd_subdirectory(share)\nendif()\n', ''),
    # Upstream omission (c453b85, src/retro/file_retro.c, a frontend added on 1 Nov 2026): its Windows branch uses TCHAR,
    # MAX_PATH and GetTempPath without including windows.h.
    ('src/retro/file_retro.c',
     '#if defined(WIN32)\nstatic TCHAR szTempFileName[MAX_PATH];\n',
     '#if defined(WIN32)\n/* Retro-Recomp modification (GPL-2.0, like this file): the declarations this branch uses. */\n#include <windows.h>\n'
     'static TCHAR szTempFileName[MAX_PATH];\n'),
    # Upstream omission (same file): the log and trace "files" default to the special names "stderr" and "stdout", which this
    # frontend opened as real files, so every run created an empty file named "stderr" in the current folder (beside an exported
    # game). Our change: those names are the standard streams (as in Hatari's own SDL file layer), never closed.
    ('src/retro/file_retro.c',
     '\t/* empty name signifies file that shouldn\'t be opened/enabled */\n\tif (!path || !*path)\n\t\treturn NULL;\n',
     '\t/* empty name signifies file that shouldn\'t be opened/enabled */\n\tif (!path || !*path)\n\t\treturn NULL;\n'
     '\t/* Retro-Recomp modification (GPL-2.0, like this file): the special log names are the standard streams. */\n'
     '\tif (!strcmp(path, "stderr"))\n\t\treturn stderr;\n\tif (!strcmp(path, "stdout"))\n\t\treturn stdout;\n'),
    ('src/retro/file_retro.c', 'FILE *File_Close(FILE *fp)\n{\n\tif (fp)\n\t\tfclose(fp);\n',
     'FILE *File_Close(FILE *fp)\n{\n\t/* Retro-Recomp modification (GPL-2.0, like this file): the standard streams stay open. */\n'
     '\tif (fp && fp != stdin && fp != stdout && fp != stderr)\n\t\tfclose(fp);\n'),
    # States go through the libretro file system like every other file (the player keeps them in memory): the plain-file branch
    # of the snapshot code (no zlib in this build) uses Hatari's VFS functions instead of the C library's. This build never
    # links Hatari's own SDL program, so the core's files may call the frontend's VFS.
    ('src/memorySnapShot.c', '#else\n\ntypedef FILE* MSS_File;\n\n#endif\n',
     '#else\n\n/* Retro-Recomp modification (GPL-2.0, like this file): snapshots through the libretro VFS. */\n#include "retro/vfs.h"\n'
     'typedef VFS_FILE MSS_File;\n\n#endif\n'),
    ('src/memorySnapShot.c', '\treturn fopen(pszFileName, pszMode);\n#endif\n', '\treturn VFS_fopen(pszFileName, pszMode);\n#endif\n'),
    ('src/memorySnapShot.c', '\tfclose(fhndl);\n#endif\n', '\tVFS_fclose(fhndl);\n#endif\n'),
    ('src/memorySnapShot.c', '\treturn fread(buf, 1, len, fhndl);\n', '\treturn (int)VFS_fread(buf, 1, len, fhndl);\n'),
    ('src/memorySnapShot.c', '\treturn fwrite(buf, 1, len, fhndl);\n', '\treturn (int)VFS_fwrite(buf, 1, len, fhndl);\n'),
    ('src/memorySnapShot.c', '\treturn fseek(fhndl, pos, SEEK_CUR);\t\t/* return -1 if error, 0 if OK */\n',
     '\treturn VFS_fseek(fhndl, pos, SEEK_CUR) < 0 ? -1 : 0;\t/* return -1 if error, 0 if OK */\n'),
    # Upstream defect (c453b85, src/floppies/ipf_dsk.c, the built-in IPF reader): capturing a state ejected and reinserted every
    # IPF disk, which decoded it again (new random weak cells) and reset its stream, so a save changed the running machine. Our
    # change: a save only stores; a restore decodes the image again (its track descriptions point into the image) and then puts
    # back the saved flux of every track, so the restored disk is the saved one, weak cells included.
    ('src/floppies/ipf_dsk.c',
     '\t\tIPF_Eject(drive);\n\n\t\tif (ipf_memsnapshot_state(bSave, &IPF_State[drive]))',
     '\t\t/* Retro-Recomp modification (BSD-3-Clause, like this file): a save leaves the drive alone. */\n'
     '\t\tif (!bSave)\n\t\t\tIPF_Eject(drive);\n\n\t\tif (ipf_memsnapshot_state(bSave, &IPF_State[drive]))'),
    ('src/floppies/ipf_dsk.c',
     '\t\tif (EmulationDrives[drive].ImageType == FLOPPY_IMAGE_TYPE_IPF)\n\t\t{\n\t\t\tif (!IPF_Insert_internal(drive,',
     '\t\t/* Retro-Recomp modification (BSD-3-Clause, like this file): the stream as the state saved it (the reinsertion below\n'
     '\t\t * forgets its track and its position in it). */\n'
     '\t\tstruct ipf_stream saved = IPF_State[drive].stream;\n'
     '\t\tif (!bSave && EmulationDrives[drive].ImageType == FLOPPY_IMAGE_TYPE_IPF)\n\t\t{\n\t\t\tif (!IPF_Insert_internal(drive,'),
    # Upstream defect, same function: after a restore the track was never selected again (the reinsertion had set it to -1) and,
    # when it was, the position in the track went back to its start, so a state saved while a disk was being read continued the
    # read from the wrong place. Our change: select the saved track, then put back the position, the jitter and the revolutions.
    ('src/floppies/ipf_dsk.c',
     '\t\t\tif (IPF_State[drive].stream.track != (unsigned int)-1)\n\t\t\t{\n\t\t\t\tint track = IPF_State[drive].stream.track;\n'
     '\t\t\t\tIPF_State[drive].stream.track = (unsigned int)-1;\n\t\t\t\tipf_select_track(&MFM_STREAMS[drive], track);\n\t\t\t}\n',
     '\t\t\t/* Retro-Recomp modification (BSD-3-Clause, like this file): the saved track and the position in it. */\n'
     '\t\t\tif (saved.track != (unsigned int)-1)\n\t\t\t{\n'
     '\t\t\t\tuint32_t revolutions = MFM_STREAMS[drive].max_revolutions, number = MFM_STREAMS[drive].RevolutionsNbr;\n'
     '\t\t\t\tIPF_State[drive].stream.track = (unsigned int)-1;\n\t\t\t\tipf_select_track(&MFM_STREAMS[drive], saved.track);\n'
     '\t\t\t\tIPF_State[drive].stream.flux_idx = saved.flux_idx;\n\t\t\t\tIPF_State[drive].stream.acc_ns = saved.acc_ns;\n'
     '\t\t\t\tIPF_State[drive].stream.jitter = saved.jitter;\n'
     '\t\t\t\tMFM_STREAMS[drive].max_revolutions = revolutions;\n\t\t\t\tMFM_STREAMS[drive].RevolutionsNbr = number;\n\t\t\t}\n'),
    ('src/floppies/ipf_dsk.c',
     '\tIPF_State[Drive].decoder = IPF_DecodeImage(pImageBuffer, ImageSize);\n\tif (!IPF_State[Drive].decoder)\n\t{\n'
     '\t\tLog_Printf(LOG_ERROR, "IPF: failed to decode image in drive %d\\n", Drive);\n\t\treturn false;\n\t}\n',
     '\t/* Retro-Recomp modification (BSD-3-Clause, like this file): when a state is restored (KeepState), the decoder read from\n'
     '\t * the state keeps the flux of every track; the fresh decode gives the track descriptions, then takes that flux. */\n'
     '\tipf_decode *restored = KeepState ? IPF_State[Drive].decoder : NULL;\n'
     '\tIPF_State[Drive].decoder = IPF_DecodeImage(pImageBuffer, ImageSize);\n\tif (!IPF_State[Drive].decoder)\n\t{\n'
     '\t\tLog_Printf(LOG_ERROR, "IPF: failed to decode image in drive %d\\n", Drive);\n\t\treturn false;\n\t}\n'
     '\tif (restored)\n\t{\n\t\tfor (int c = 0; c < IPF_MAX_CYLINDER; c++)\n\t\t\tfor (int h = 0; h < IPF_MAX_HEAD; h++)\n\t\t\t{\n'
     '\t\t\t\tfree(IPF_State[Drive].decoder->tracks[c][h].flux);\n'
     '\t\t\t\tIPF_State[Drive].decoder->tracks[c][h] = restored->tracks[c][h];\n\t\t\t}\n\t\tfree(restored);\n\t}\n'),
    # Upstream defect (same file, ipf_cells_to_flux): the time from the last flux transition of a track to its index was stored as
    # one more interval, that is a flux transition exactly at the index. A track is a circle: where data crosses the index (a sector
    # written across it, a protection Kick Off 2 uses on five tracks) that phantom transition corrupts the bits after the index, and
    # the game finds its file damaged. Our change: that remaining time is added to the first interval (from the last transition of
    # one revolution to the first of the next); the revolution keeps its length, the index pulse moves by at most a few cells.
    ('src/floppies/ipf_dsk.c',
     '\t\t/* Trailing gap from last flux back to index so intervals sum to track length */\n'
     '\t\tif (flux_count >= flux_alloc)\n\t\t{\n\t\t\tuint32_t *nf = realloc(flux, (flux_count + 1) * sizeof(uint32_t));\n'
     '\t\t\tif (!nf)\n\t\t\t{\n\t\t\t\tfree(flux);\n\t\t\t\treturn false;\n\t\t\t}\n\t\t\tflux = nf;\n\t\t}\n'
     '\t\tflux[flux_count++] = total_time - last_flux;\n',
     '\t\t/* Retro-Recomp modification (BSD-3-Clause, like this file): the time from the last transition back to the index joins\n'
     '\t\t * the first interval (the track is a circle: no transition at the index), so the intervals still sum to the track. */\n'
     '\t\tflux[0] += total_time - last_flux;\n'),
    # Hatari's random numbers (weak floppy cells, a timer jitter) came from the C library's rand(): not saved in states and not
    # the same sequence on Windows and Linux. Our change: a portable generator whose state is saved with the machine (last, so a
    # restore that decodes an IPF image again does not change the sequence that follows).
    ('src/utils.c', '#include "utils.h"\n',
     '#include "utils.h"\n/* Retro-Recomp modification (GPL-2.0, like this file): the generator below is saved in states. */\n'
     '#include "main.h"\n#include "memorySnapShot.h"\n'),
    ('src/utils.c',
     'void\tHatari_srand ( unsigned int seed )\n{\n\tsrand(seed);\n}\n\n\nint\tHatari_rand ( void )\n{\n\treturn rand();\n}\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): a portable linear congruential generator (15-bit results, as\n'
     ' * the smallest RAND_MAX), the same on every system, and its state saved in memory snapshots. */\n'
     'static uint32_t Hatari_rand_state = 1;\n\n'
     'void\tHatari_srand ( unsigned int seed )\n{\n\tHatari_rand_state = seed;\n}\n\n\n'
     'int\tHatari_rand ( void )\n{\n\tHatari_rand_state = Hatari_rand_state * 1103515245u + 12345u;\n'
     '\treturn (int)((Hatari_rand_state >> 16) & 0x7fff);\n}\n\n\n'
     'void\tHatari_rand_MemorySnapShot_Capture ( int bSave )\n{\n\t(void)bSave;\n'
     '\tMemorySnapShot_Store(&Hatari_rand_state, sizeof(Hatari_rand_state));\n}\n'),
    ('src/includes/utils.h', 'extern int\tHatari_rand\t\t( void );\n',
     'extern int\tHatari_rand\t\t( void );\n/* Retro-Recomp modification (GPL-2.0, like this file). */\n'
     'extern void\tHatari_rand_MemorySnapShot_Capture\t( int bSave );\n'),
    ('src/memorySnapShot.c', '#include "falcon/nvram.h"\n', '#include "falcon/nvram.h"\n#include "utils.h"\n'),
    ('src/memorySnapShot.c', '\t\tMC146818_MemorySnapShot_Capture(true);\n',
     '\t\tMC146818_MemorySnapShot_Capture(true);\n\t\tHatari_rand_MemorySnapShot_Capture(true);\t/* Retro-Recomp modification */\n'),
    ('src/memorySnapShot.c', '\t\tMC146818_MemorySnapShot_Capture(false);\n',
     '\t\tMC146818_MemorySnapShot_Capture(false);\n\t\tHatari_rand_MemorySnapShot_Capture(false);\t/* Retro-Recomp modification */\n'),
    # The hook of the cycle-exact 68000 loop (the loop of a plain ST): before each instruction runs, the player's step function
    # is asked first; it counts the instruction, records it when the conversion observes, or runs a guarded native step of it
    # (the very handler the table would call) and answers true. NULL (Hatari alone): the table, as before.
    ('src/cpu/newcpu.c', 'static void m68k_run_1_ce (void)\n{\n\tstruct regstruct *r = &regs;\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the step hook of the cycle-exact 68000 loop. */\n'
     'bool (*rr_hatari_step)(uae_u32 pc, uae_u32 opcode) = NULL;\n\n'
     'static void m68k_run_1_ce (void)\n{\n\tstruct regstruct *r = &regs;\n'),
    ('src/cpu/newcpu.c',
     '\t\t\t\t(*cpufunctbl_noret[r->opcode])(r->opcode);\n\t\t\t\tif (!regs.loop_mode)\n\t\t\t\t\tregs.ird = regs.opcode;\n'
     '\t\t\t\tregs.instruction_cnt++;\n\t\t\t\twait_memory_cycles();',
     '\t\t\t\t/* Retro-Recomp modification (GPL-2.0, like this file): the step hook first, else the table. */\n'
     '\t\t\t\tif (!(rr_hatari_step && rr_hatari_step(r->instruction_pc, r->opcode)))\n'
     '\t\t\t\t\t(*cpufunctbl_noret[r->opcode])(r->opcode);\n\t\t\t\tif (!regs.loop_mode)\n\t\t\t\t\tregs.ird = regs.opcode;\n'
     '\t\t\t\tregs.instruction_cnt++;\n\t\t\t\twait_memory_cycles();'),
    # Upstream defect (c453b85, src/floppies/ipf_dsk.c, ipf_generate_track; the draw of the write splice is MAME's): the splice is
    # three inverted cells at the end of the last block's gap. A track whose last block has no gap (data runs to the end of the
    # track: the protected tracks 2 to 6 of Kick Off 2) has it on the first three cells of the track, here the first A1 sync mark of
    # the ID field of sector 1: the field then has two syncs, the WD1772 needs three, and Read Sector answers "record not found"
    # (the game stops on "Master file not present or damaged"). The same cells are also inside the data of the 1024-byte sector 0
    # (a wrong byte, so a wrong CRC). Our change: the splice is drawn only where its three cells lie in gaps, never over data;
    # every ordinary track keeps it where it was.
    ('src/floppies/ipf_dsk.c',
     '\tipf_mark_track_splice(track, splice_pos[t->block_count-1], t->size_cells);\n',
     '\t/* Retro-Recomp modification (BSD-3-Clause, like this file): the splice (three inverted cells) only where they lie in gaps. */\n'
     '\t{\n\t\tbool splice_in_gap = true;\n\t\tfor (int s = 0; s < 3; s++)\n\t\t{\n'
     '\t\t\tuint32_t at = (splice_pos[t->block_count-1] + s) % t->size_cells;\n\t\t\tbool in_gap = false;\n'
     '\t\t\tfor (uint32_t b = 0; b != t->block_count; b++)\n\t\t\t\tif (at >= gap_pos[b] && at < data_pos[b+1])\n'
     '\t\t\t\t\tin_gap = true;\n\t\t\tif (!in_gap)\n\t\t\t\tsplice_in_gap = false;\n\t\t}\n'
     '\t\tif (splice_in_gap)\n\t\t\tipf_mark_track_splice(track, splice_pos[t->block_count-1], t->size_cells);\n\t}\n'),
    # A restored state continues the unbroken run (G6). Hatari's restore ejects and reinserts the floppies after the controller's
    # state came back: the index pulse's position, the head's loaded track and the disk-change signal restart, so the next read
    # meets the disk elsewhere. The drives are restored again once the floppies are back.
    ('src/fdc.c',
     '\tMemorySnapShot_Store(&FDC_DRIVES, sizeof(FDC_DRIVES));\n',
     '\tMemorySnapShot_Store(&FDC_DRIVES, sizeof(FDC_DRIVES));\n'
     '\t/* Retro-Recomp modification (GPL-2.0, like this file): see rr_fdc_restore_drives. */\n'
     '\tif ( !bSave )\n\t\tmemcpy ( rr_restored_drives , FDC_DRIVES , sizeof ( FDC_DRIVES ) );\n'),
    ('src/fdc.c',
     '/**\n * Save/Restore snapshot of local variables(\'MemorySnapShot_Store\' handles type)\n */\nvoid	FDC_MemorySnapShot_Capture(bool bSave)\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): what the snapshot held for the drives, put back after the restore\n'
     ' * ejected and reinserted the floppies (memorySnapShot.c). */\n'
     'static FDC_DRIVE_STRUCT rr_restored_drives[ MAX_FLOPPYDRIVES ];\n'
     'void	rr_fdc_restore_drives ( void )\n{\n\tmemcpy ( FDC_DRIVES , rr_restored_drives , sizeof ( FDC_DRIVES ) );\n}\n\n'
     '/**\n * Save/Restore snapshot of local variables(\'MemorySnapShot_Store\' handles type)\n */\nvoid	FDC_MemorySnapShot_Capture(bool bSave)\n'),
    ('src/memorySnapShot.c',
     '\t\tKFS_MemorySnapShot_Capture(false);\t\t\t/* After fdc/floppy are restored, as KFS depends on them */\n',
     '\t\tKFS_MemorySnapShot_Capture(false);\t\t\t/* After fdc/floppy are restored, as KFS depends on them */\n'
     '\t\t{ /* Retro-Recomp modification (GPL-2.0, like this file): see src/fdc.c */\n'
     '\t\t\textern void rr_fdc_restore_drives ( void );\n\t\t\trr_fdc_restore_drives ();\n\t\t}\n'),
    # The restore's own reset must not reach the player's speakers (its mixing buffer of silence, in the frame that follows a load).
    ('src/memorySnapShot.c',
     'void MemorySnapShot_Restore_Do(void)\n{\n\tuint32_t magic;\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): set while a restore runs; the session drops the sound it would send. */\n'
     'int rr_snapshot_restoring;\n\n'
     'void MemorySnapShot_Restore_Do(void)\n{\n\tuint32_t magic;\n'),
    ('src/memorySnapShot.c',
     '\tif (MemorySnapShot_OpenFile(Temp_FileName, false, Temp_Confirm))\n\t{\n\t\tConfiguration_MemorySnapShot_Capture(false);\n',
     '\tif (MemorySnapShot_OpenFile(Temp_FileName, false, Temp_Confirm))\n\t{\n\t\trr_snapshot_restoring = 1;\n\t\tConfiguration_MemorySnapShot_Capture(false);\n'),
    ('src/memorySnapShot.c',
     '\t\tMemorySnapShot_CloseFile();\n\n\t\t/* changes may affect also info shown in statusbar */\n',
     '\t\tMemorySnapShot_CloseFile();\n'
     '\t\t/* Retro-Recomp modification (GPL-2.0, like this file): a key the snapshot holds down is released, as the host released it before the load\n'
     '\t\t * (the host sends changes only: a key held at the save and let go before the load would stay down in the guest). */\n'
     '\t\t{\n\t\t\tint rr_scan;\n\t\t\tfor ( rr_scan = 1 ; rr_scan < (int)( sizeof ( Keyboard.KeyStates ) / sizeof ( Keyboard.KeyStates[0] ) ) ; rr_scan++ )\n'
     '\t\t\t\tif ( Keyboard.KeyStates[rr_scan] )\n\t\t\t\t{\n\t\t\t\t\tIKBD_PressSTKey ( (uint8_t)rr_scan , false );\n\t\t\t\t\tKeyboard.KeyStates[rr_scan] = false;\n\t\t\t\t}\n\t\t}\n'
     '\t\trr_snapshot_restoring = 0;\n\n\t\t/* changes may affect also info shown in statusbar */\n'),
    # The sound continues too: the filters' memory and the mixing buffer that a restore clears (Reset_Cold) are part of the state.
    ('src/sound.c',
     'ymsample	Subsonic_IIR_HPF_Left(ymsample x0)\n{\n\tstatic	yms32	x1 = 0, y1 = 0, y0 = 0;\n\n\tif ( YM2149_HPF_Filter == YM2149_HPF_FILTER_NONE )\n\t\treturn x0;\n\n\ty1 += ((x0 - x1) * 32768) - (y0 * 64);\n\ty0 = y1 / 32768;\n\tx1 = x0;\n\n\treturn y0;\n}\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the memory of the four filters below is kept in a state. */\n'
     'static yms32	rr_hpf_left[ 3 ] , rr_hpf_right[ 3 ] , rr_lpf[ 2 ] , rr_pwm[ 2 ];\n\n'
     'ymsample	Subsonic_IIR_HPF_Left(ymsample x0)\n{\n\tif ( YM2149_HPF_Filter == YM2149_HPF_FILTER_NONE )\n\t\treturn x0;\n\n'
     '\trr_hpf_left[ 1 ] += ((x0 - rr_hpf_left[ 0 ]) * 32768) - (rr_hpf_left[ 2 ] * 64);\n\trr_hpf_left[ 2 ] = rr_hpf_left[ 1 ] / 32768;\n\trr_hpf_left[ 0 ] = x0;\n\n\treturn rr_hpf_left[ 2 ];\n}\n'),
    ('src/sound.c',
     'ymsample	Subsonic_IIR_HPF_Right(ymsample x0)\n{\n\tstatic	yms32	x1 = 0, y1 = 0, y0 = 0;\n\n\tif ( YM2149_HPF_Filter == YM2149_HPF_FILTER_NONE )\n\t\treturn x0;\n\n\ty1 += ((x0 - x1) * 32768) - (y0 * 64);\n\ty0 = y1 / 32768;\n\tx1 = x0;\n\n\treturn y0;\n}\n',
     'ymsample	Subsonic_IIR_HPF_Right(ymsample x0)\n{\n\tif ( YM2149_HPF_Filter == YM2149_HPF_FILTER_NONE )\n\t\treturn x0;\n\n'
     '\trr_hpf_right[ 1 ] += ((x0 - rr_hpf_right[ 0 ]) * 32768) - (rr_hpf_right[ 2 ] * 64);\n\trr_hpf_right[ 2 ] = rr_hpf_right[ 1 ] / 32768;\n\trr_hpf_right[ 0 ] = x0;\n\n\treturn rr_hpf_right[ 2 ];\n}\n'),
    ('src/sound.c',
     'static ymsample	LowPassFilter(ymsample x0)\n{\n\tstatic	yms32 y0 = 0, x1 = 0;\n\n\tif (x0 >= y0)\n\t/* YM Pull up:   fc = 7586.1 Hz (44.1 KHz), fc = 8257.0 Hz (48 KHz) */\n\t\ty0 = (3*(x0 + x1) + (y0<<1)) >> 3;\n\telse\n\t/* R8 Pull down: fc = 1992.0 Hz (44.1 KHz), fc = 2168.0 Hz (48 KHz) */\n\t\ty0 = ((x0 + x1) + (6*y0)) >> 3;\n\n\tx1 = x0;\n\treturn y0;\n}\n',
     'static ymsample	LowPassFilter(ymsample x0)\n{\n\tif (x0 >= rr_lpf[ 0 ])\n\t/* YM Pull up:   fc = 7586.1 Hz (44.1 KHz), fc = 8257.0 Hz (48 KHz) */\n\t\trr_lpf[ 0 ] = (3*(x0 + rr_lpf[ 1 ]) + (rr_lpf[ 0 ]<<1)) >> 3;\n\telse\n\t/* R8 Pull down: fc = 1992.0 Hz (44.1 KHz), fc = 2168.0 Hz (48 KHz) */\n\t\trr_lpf[ 0 ] = ((x0 + rr_lpf[ 1 ]) + (6*rr_lpf[ 0 ])) >> 3;\n\n\trr_lpf[ 1 ] = x0;\n\treturn rr_lpf[ 0 ];\n}\n'),
    ('src/sound.c',
     'static ymsample	PWMaliasFilter(ymsample x0)\n{\n\tstatic	yms32 y0 = 0, x1 = 0;\n\n\tif (x0 >= y0)\n\t/* YM Pull up   */\n\t\ty0 = x0;\n\telse\n\t/* R8 Pull down */\n\t\ty0 = (3*(x0 + x1) + (y0<<1)) >> 3;\n\n\tx1 = x0;\n\treturn y0;\n}\n',
     'static ymsample	PWMaliasFilter(ymsample x0)\n{\n\tif (x0 >= rr_pwm[ 0 ])\n\t/* YM Pull up   */\n\t\trr_pwm[ 0 ] = x0;\n\telse\n\t/* R8 Pull down */\n\t\trr_pwm[ 0 ] = (3*(x0 + rr_pwm[ 1 ]) + (rr_pwm[ 0 ]<<1)) >> 3;\n\n\trr_pwm[ 1 ] = x0;\n\treturn rr_pwm[ 0 ];\n}\n'),
    ('src/sound.c',
     '\tMemorySnapShot_Store(&pos_fract_weighted_n, sizeof(pos_fract_weighted_n));\n',
     '\tMemorySnapShot_Store(&pos_fract_weighted_n, sizeof(pos_fract_weighted_n));\n\n'
     '\t/* Retro-Recomp modification (GPL-2.0, like this file): the filters\' memory and the mixing buffer, so the sound continues. */\n'
     '\tMemorySnapShot_Store(rr_hpf_left, sizeof(rr_hpf_left));\n\tMemorySnapShot_Store(rr_hpf_right, sizeof(rr_hpf_right));\n'
     '\tMemorySnapShot_Store(rr_lpf, sizeof(rr_lpf));\n\tMemorySnapShot_Store(rr_pwm, sizeof(rr_pwm));\n'
     '\tMemorySnapShot_Store(AudioMixBuffer, sizeof(AudioMixBuffer));\n\tMemorySnapShot_Store(&AudioMixBuffer_pos_write, sizeof(AudioMixBuffer_pos_write));\n'
     '\tMemorySnapShot_Store(&AudioMixBuffer_pos_read, sizeof(AudioMixBuffer_pos_read));\n\tMemorySnapShot_Store(&AudioMixBuffer_pos_write_avi, sizeof(AudioMixBuffer_pos_write_avi));\n'
     '\tMemorySnapShot_Store(&nGeneratedSamples, sizeof(nGeneratedSamples));\n\tMemorySnapShot_Store(&bEnvelopeFreqFlag, sizeof(bEnvelopeFreqFlag));\n'
     '\tMemorySnapShot_Store(&Sound_BufferIndexNeedReset, sizeof(Sound_BufferIndexNeedReset));\n'),
    # What a game writes to its disks (G7): Hatari's built-in IPF path refuses every write with "record not found", and only its
    # ST path keeps a write, for the session. The controller now hands each written sector of any format to the session, and a
    # read of that sector returns what was written (same timing as the track gives, CRC good).
    ('src/fdc.c',
     'static uint8_t	FDC_WriteSector_MFM ( uint8_t Drive , uint8_t Track , uint8_t Sector , uint8_t Side , int SectorSize )\n{\n\treturn FDC_STR_BIT_RNF;\n}\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the session keeps the sector (see FDCEMU_RUN_WRITESECTORS_CRC). */\n'
     'static uint8_t	FDC_WriteSector_MFM ( uint8_t Drive , uint8_t Track , uint8_t Sector , uint8_t Side , int SectorSize )\n{\n\treturn rr_fdc_sector_written ? 0 : FDC_STR_BIT_RNF;\n}\n'),
    ('src/fdc.c',
     '\t\tif ( FDC.Status_Temp & FDC_STR_BIT_RNF )\t\t/* Sector FDC.SR was not found */\n',
     '\t\t/* Retro-Recomp modification (GPL-2.0, like this file): a sector the game wrote reads back as written. */\n'
     '\t\tif ( !( FDC.Status_Temp & FDC_STR_BIT_RNF ) && rr_fdc_sector_read )\n'
     '\t\t{\n'
     '\t\t\tstatic uint8_t rr_sector[ 8192 ];\n'
     '\t\t\tint rr_size = FDC_Buffer_Get_Size () , rr_i;\n'
     '\t\t\tif ( rr_size <= (int)sizeof ( rr_sector ) && rr_fdc_sector_read ( FDC.DriveSelSignal , FDC_DRIVES[ FDC.DriveSelSignal ].HeadTrack ,\n'
     '\t\t\t\tFDC.SideSignal , FDC.SR , rr_sector , rr_size ) )\n'
     '\t\t\t{\n'
     '\t\t\t\tfor ( rr_i = 0 ; rr_i < rr_size ; rr_i++ )\n'
     '\t\t\t\t\tFDC_BUFFER.Data[ rr_i ].Byte = rr_sector[ rr_i ];\n'
     '\t\t\t\tFDC.Status_Temp &= ~FDC_STR_BIT_CRC_ERROR;\n'
     '\t\t\t}\n'
     '\t\t}\n\n'
     '\t\tif ( FDC.Status_Temp & FDC_STR_BIT_RNF )\t\t/* Sector FDC.SR was not found */\n'),
    ('src/fdc.c',
     '\t\tif ( Status & FDC_STR_BIT_RNF )\t\t\t\t/* Sector FDC.SR was not correctly written */\n',
     '\t\t/* Retro-Recomp modification (GPL-2.0, like this file): the session keeps what was written, whatever the format. */\n'
     '\t\tif ( !( Status & FDC_STR_BIT_RNF ) && rr_fdc_sector_written )\n'
     '\t\t{\n'
     '\t\t\tstatic uint8_t rr_sector[ 8192 ];\n'
     '\t\t\tint rr_size = FDC_Buffer_Get_Size () , rr_i;\n'
     '\t\t\tif ( rr_size <= (int)sizeof ( rr_sector ) )\n'
     '\t\t\t{\n'
     '\t\t\t\tfor ( rr_i = 0 ; rr_i < rr_size ; rr_i++ )\n'
     '\t\t\t\t\trr_sector[ rr_i ] = FDC_Buffer_Read_Byte_pos ( rr_i );\n'
     '\t\t\t\trr_fdc_sector_written ( FDC.DriveSelSignal , FDC_DRIVES[ FDC.DriveSelSignal ].HeadTrack ,\n'
     '\t\t\t\t\tFDC.SideSignal , FDC.SR , rr_sector , rr_size );\n'
     '\t\t\t}\n'
     '\t\t}\n\n'
     '\t\tif ( Status & FDC_STR_BIT_RNF )\t\t\t\t/* Sector FDC.SR was not correctly written */\n'),
    # A write after a seek without verify (EmuTOS seeks so; TOS verifies): Hatari's read commands load the track under the head, its write command does not, as an MFM write only ever ended
    # in "record not found". The write looked for its sector on the track last loaded and failed (The Lurking Horror's save on EmuTOS: tools/atarist_saves_game.py).
    ('src/fdc.c',
     '\t\tif ( Floppy_ImageIsMFM ( EmulationDrives[ FDC.DriveSelSignal ].ImageType ) )\n'
     '\t\t\tFDC_DRIVES[ FDC.DriveSelSignal ].IndexPulse_Mode = FDC_INDEX_PULSE_MODE_BIT_STREAM;\n\n'
     '\t\tFDC.CommandState = FDCEMU_RUN_WRITESECTORS_WRITEDATA_NEXT_SECTOR_HEADER;\n',
     '\t\t/* Retro-Recomp modification (GPL-2.0, like this file): the track under the head, as the read commands load it. */\n'
     '\t\tif ( Floppy_ImageIsMFM ( EmulationDrives[ FDC.DriveSelSignal ].ImageType ) )\n'
     '\t\t{\n'
     '\t\t\tif ( FDC_LoadTrack_MFM ( FDC.DriveSelSignal , FDC_DRIVES[ FDC.DriveSelSignal ].HeadTrack , FDC.SideSignal ) != 0 )\n'
     '\t\t\t{\n'
     '\t\t\t\tFDC.CommandState = FDCEMU_RUN_WRITESECTORS_RNF;\n'
     '\t\t\t\tFdcCycles = FDC_DELAY_CYCLE_COMMAND_IMMEDIATE;\n'
     '\t\t\t\tbreak;\n'
     '\t\t\t}\n'
     '\t\t\tFDC_DRIVES[ FDC.DriveSelSignal ].IndexPulse_Mode = FDC_INDEX_PULSE_MODE_BIT_STREAM;\n'
     '\t\t}\n\n'
     '\t\tFDC.CommandState = FDCEMU_RUN_WRITESECTORS_WRITEDATA_NEXT_SECTOR_HEADER;\n'),
    ('src/fdc.c',
     'static uint8_t	FDC_WriteSector_ST ( uint8_t Drive , uint8_t Track , uint8_t Sector , uint8_t Side , int SectorSize );\n',
     '/* Retro-Recomp modification (GPL-2.0, like this file): the sectors a game writes, kept by the session (atarist_session.c). */\n'
     'extern void (*rr_fdc_sector_written) ( int Drive , int Track , int Side , int Sector , const uint8_t *Data , int Size );\n'
     'extern int (*rr_fdc_sector_read) ( int Drive , int Track , int Side , int Sector , uint8_t *Data , int Size );\n'
     'static uint8_t	FDC_WriteSector_ST ( uint8_t Drive , uint8_t Track , uint8_t Sector , uint8_t Side , int SectorSize );\n'),
    # The desktop autostart (retrorecomp/atarist_disk.py): whether the TOS opened the desktop file Hatari serves, i.e. whether the
    # boot reached the desktop, so that a conversion keeps the autostart only for a disk that needs it.
    ('src/inffile.c',
     'const char INFFILE_fileid[] = "Hatari inffile.c";\n',
     'const char INFFILE_fileid[] = "Hatari inffile.c";\n'
     '/* Retro-Recomp modification (GPL-2.0, like this file): set when the TOS opens the virtual INF file. */\nint rr_inf_opened;\n'),
    ('src/inffile.c',
     '\t\tLog_Printf(LOG_DEBUG, "Virtual INF file \'%s\' matched.\\n", filename);\n',
     '\t\tLog_Printf(LOG_DEBUG, "Virtual INF file \'%s\' matched.\\n", filename);\n\t\trr_inf_opened = 1;\n'),
    # The detector above, called from the MFP's register handlers (each old text is the line the call goes before or after).
    ('src/mfp.c', '#define\tPATCH_TIMER_TDDR_FAKE\t\t0x64\t\t/* TDDR value to slow down timer D */\n',
     '#define\tPATCH_TIMER_TDDR_FAKE\t\t0x64\t\t/* TDDR value to slow down timer D */\n' + TIMER_D_DETECTOR),
    ('src/mfp.c', '\t/* Special case for the main MFP when bPatchTimerD is used */\n',
     '\trr_timer_d_note ( RR_TD_TDDR_READ , 0 );\t/* Retro-Recomp modification */\n'
     '\t/* Special case for the main MFP when bPatchTimerD is used */\n'),
    ('src/mfp.c', '\tIoMem[IoAccessCurrentAddress] = pMFP->TCDCR;\n',
     '\trr_timer_d_note ( RR_TD_TCDCR_READ , 0 );\t/* Retro-Recomp modification */\n\tIoMem[IoAccessCurrentAddress] = pMFP->TCDCR;\n'),
    ('src/mfp.c', '\tpMFP->IERB = IoMem[IoAccessCurrentAddress];\n\tpMFP->IPRB &= pMFP->IERB;\n',
     '\tpMFP->IERB = IoMem[IoAccessCurrentAddress];\n\trr_timer_d_note ( RR_TD_ENABLE_WRITE , 0 );\t/* Retro-Recomp modification */\n'
     '\tpMFP->IPRB &= pMFP->IERB;\n'),
    ('src/mfp.c', '\tpMFP->IMRB = IoMem[IoAccessCurrentAddress];\n',
     '\tpMFP->IMRB = IoMem[IoAccessCurrentAddress];\n\trr_timer_d_note ( RR_TD_ENABLE_WRITE , 0 );\t/* Retro-Recomp modification */\n'),
    ('src/mfp.c', '\tnew_tcdcr = IoMem[IoAccessCurrentAddress];\n\told_tcdcr = pMFP->TCDCR;\n',
     '\tnew_tcdcr = IoMem[IoAccessCurrentAddress];\n\trr_timer_d_note ( RR_TD_TCDCR_WRITE , new_tcdcr );\t/* Retro-Recomp modification */\n'
     '\told_tcdcr = pMFP->TCDCR;\n'),
    ('src/mfp.c', '\t/* Patch Timer D for better performance ? */\n',
     '\trr_timer_d_note ( RR_TD_TDDR_WRITE , 0 );\t/* Retro-Recomp modification */\n\t/* Patch Timer D for better performance ? */\n'),
    ('src/CMakeLists.txt',
     'add_library(retro-hatari MODULE\n',
     '# Retro-Recomp modification (GPL-2.0, like this file): the core is linked into the player.\n'
     'add_library(retro-hatari STATIC\n'),
]
# A disk change seen after a game's own loader (The Pawn's save, 21 December 2026): Hatari shows the write-protect signal of a disk
# being ejected after a type I command only, in its own FDC (after any command for IPF images). A game that leaves the controller after
# a type II command then saves with the previous disk's layout. On purpose, not verified on a real WD1772 (docs/ATARI_ST.md, known limits).
REPLACEMENTS += [
    ('src/fdc.c', '\t\t\t\tDiskControllerByte = FDC.STR;\n',
     "\t\t\t\tDiskControllerByte = FDC.STR;\n"
     "\t\t\t\t/* Retro-Recomp modification (GPL-2.0, like this file): a disk being ejected shows the write-protect signal after any\n"
     "\t\t\t\t * command, as the IPF path below does, so that TOS sees the player's disk change. */\n"
     "\t\t\t\tif ( !FDC.StatusTypeI && FDC.DriveSelSignal >= 0 && Floppy_DriveTransitionUpdateState ( FDC.DriveSelSignal ) == 1 )\n"
     "\t\t\t\t\tDiskControllerByte |= FDC_STR_BIT_WPRT;\n"),
]
# The lean in-memory snapshot for multiplayer rollback (a state's memory image, the digest, a generator of our own): its own module.
REPLACEMENTS += ROLLBACK_REPLACEMENTS

# What the configure step is given: the libretro frontend only, every optional library left out (found or not on the host).
DISABLED_PACKAGES = ('SDL3', 'SDL2', 'CapsImage', 'ZLIB', 'PNG', 'Readline', 'Capstone', 'PortMidi', 'X11', 'LibArchive',
                     'PortAudio', 'Udev')
OPTIONS = ('-DENABLE_HATARI=OFF', '-DENABLE_TOOLS=OFF', '-DENABLE_LIBRETRO=ON', '-DENABLE_DSP_EMU=OFF',
           '-DENABLE_TRACING=OFF', '-DENABLE_MAN_PAGES=OFF', '-DENABLE_SMALL_MEM=OFF')


def adaptation_digest() -> str:
    """What the adapted tree depends on besides the pin: the copied parts, the replacements and the configure options."""
    value = hashlib.sha256(b'atarist-hatari-adaptation\0' + str(FORMAT).encode() + b'\0' + HATARI_REV.encode())
    for part in COPIED:
        value.update(b'\0copy\0' + part.encode())
    for rel, old, new in REPLACEMENTS:
        value.update(b'\0' + rel.encode() + b'\0' + old.encode() + b'\0' + new.encode())
    for item in (*DISABLED_PACKAGES, *OPTIONS):
        value.update(b'\0opt\0' + item.encode())
    return value.hexdigest()


def source(emit=print) -> Path:
    """The pinned Hatari checkout under `.deps` (cloned when missing, brought to the pin when clean at another, refused when edited)."""
    from .conversion_common import pinned_checkout
    from .core import run
    target = ROOT / '.deps' / 'hatari'

    def git(*arguments, **options):
        return run(['git', '-C', target, *arguments], **options)

    def clone():
        emit('Atari ST: fetching Hatari at its pinned revision.')
        run(['git', 'clone', '--no-hardlinks', HATARI_REPOSITORY, target])
        git('checkout', '--detach', HATARI_REV)

    pinned_checkout(target, HATARI_REV, git, present=target.exists(), clone=clone, upstream='Hatari', name='Atari ST', emit=emit,
                    dirty=lambda: ValueError('Hatari sources changed; the converter adapts a copy.'))
    return target


def adapt(checkout: Path, target: Path) -> Path:
    """Copy the needed parts of the checkout to `target/hatari` and apply the replacements; returns the adapted tree. Done once
    per adaptation digest (a `ready.json` beside it)."""
    ready = target / 'ready.json'
    digest = adaptation_digest()
    tree = target / 'hatari'
    try:
        if json.loads(ready.read_text(encoding='utf-8')).get('adaptation') == digest and tree.is_dir():
            return tree
    except (OSError, ValueError):
        pass
    if tree.exists():
        shutil.rmtree(tree)
    tree.mkdir(parents=True)
    for part in COPIED:
        origin = checkout / part
        (shutil.copytree if origin.is_dir() else shutil.copy2)(origin, tree / part)
    for rel, old, new in REPLACEMENTS:
        path = tree / rel
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'Hatari {rel}: the pinned text was not found exactly once.')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
    ready.write_text(json.dumps({'revision': HATARI_REV, 'adaptation': digest, 'replacements': len(REPLACEMENTS)}) + '\n',
                     encoding='utf-8')
    return tree


def configure_arguments(libretro_include: Path) -> list[str]:
    """The options of Hatari's own configure step (the toolchain's arguments are added by the caller)."""
    return [*OPTIONS, f'-DLIBRETRO_INCLUDE_DIR={libretro_include.as_posix()}', '-DCMAKE_BUILD_TYPE=Release',
            *(f'-DCMAKE_DISABLE_FIND_PACKAGE_{name}=TRUE' for name in DISABLED_PACKAGES)]
