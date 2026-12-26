"""Private adapter for the pinned NESRecomp host; never edit its checkout."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil

from .core import replace_once, slug
from .paths import ASSETS
from .nes_machine import prepare_machine
from .nes_build import stage_native
from . import __version__, hostkit


# The end of a multiplayer match (session ABI 8, session_save_commit), in cyc_host.c after cyc_save.inc.
SESSION_COMMIT = """
/* Multiplayer (session ABI 8, session_save_commit): when a match ends cleanly the host's own save files are written back once
 * from the machine's memory, atomically (save_write: a temporary file, then a rename), the previous file then kept as <file>.bak
 * (save_read.h: it takes that name once the new one is in place). A file already equal to the memory, or a blank memory with no file yet, is left alone, as at the end of a game played alone. A
 * file that another program holds, since the start or now, is not replaced: the answer is false, and the kit tells the host. */
static const char *retro_commit_file, *retro_commit_datach;
static bool retro_write_kept(const char *path, unsigned region, unsigned *tries) {
    wchar_t wide[32768];
    RrSaveKeep keep;
    if (!rr_from_utf8(path, wide, 32768) || !rr_save_keep(&keep, wide, tries)) return false;
    bool ok;
    do ok = save_write(path, region); while (!ok && rr_save_again(tries));
    rr_save_kept(&keep, ok, tries);
    return ok;
}
bool rr_nes_session_save_commit(void) {
    const bool allowed = !rr_nes_saves_blocked();      /* a match's end: no; a phone's player who leaves the screen, alone: yes, and still after */
    rr_nes_saves_allowed(true);
    bool ok = true;
    unsigned tries = RR_SAVE_TRIES;
    for (unsigned region = 0; region < 2; ++region) {
        const char *path = region ? retro_commit_datach : retro_commit_file;
        const size_t n = cyc_nvram_size(region);
        if (!path || !n) continue;
        if (save_hold[region].held) { ok = false; continue; }
        uint8_t *now = (uint8_t *)malloc(n), *disk = NULL;
        size_t size = 0;
        if (!now || !cyc_nvram_export(region, now, n)) { free(now); ok = false; continue; }
        const RrSaveFound found = rr_save_read_by(save_open_read, path, n, &tries, &disk, &size);
        const bool exists = found == RR_SAVE_READ, same = exists && size == n && !memcmp(disk, now, n);
        const bool blank_new = !exists && region == 0 && retro_auto_save && retro_initial_save &&
                               n == retro_initial_size && !memcmp(now, retro_initial_save, n);
        if (found == RR_SAVE_HELD) ok = false;
        else if (!blank_new && !same) ok = retro_write_kept(path, region, &tries) && ok;
        free(disk); free(now);
    }
    rr_nes_saves_allowed(allowed);
    return ok;
}
"""


# The command line's paths in UTF-8 on Windows, as every path of this host (nes_open.h). A game started by its player has no argument.
ARGUMENTS = """
#ifdef _WIN32
#include <shellapi.h>
static char **retro_arguments(int *argc, char **argv) {
    int count = 0;
    wchar_t **given = *argc > 1 ? CommandLineToArgvW(GetCommandLineW(), &count) : NULL;
    char **out = given ? (char **)calloc((size_t)count + 1, sizeof *out) : NULL;
    for (int i = 0; out && i < count; ++i) {
        const size_t room = 4 * wcslen(given[i]) + 1;
        if (!(out[i] = (char *)malloc(room)) || !rr_to_utf8(given[i], out[i], room)) return argv;
    }
    if (given) LocalFree(given);
    if (!out) return argv;
    *argc = count;
    return out;      /* kept until the process ends, as argv is */
}
#endif
"""


def open_by_utf8(source: str) -> str:
    """Every file this text opens, by its UTF-8 path (native/nes_open.h, which the text includes itself)."""
    return re.sub(r'\bfopen\(', 'rr_nes_fopen(', source)


def adapt_saves(saves: str) -> str:
    """The engine's save file (cyc_save.inc) for a game: the notes at each patch say why. The engine writes a temporary file and
    puts it in place; that stays as it is."""
    # Windows: the wide calls instead of the narrow ones, which do not find a folder whose name has an accent (nes_open.h).
    saves = replace_once(saves, '#include <errno.h>\n', '#include <errno.h>\n#include "nes_open.h"\n#include "save_misspelled.h"\n')
    saves = replace_once(saves, '#define save_open(path) _open(path,_O_WRONLY|_O_CREAT|_O_EXCL|_O_BINARY,_S_IREAD|_S_IWRITE)',
                         '#define save_open(path) rr_nes_create(path)')
    saves = replace_once(saves, """    char *x=_fullpath(NULL,a,0), *y=_fullpath(NULL,b,0);
    bool distinct=x && y && _stricmp(x,y)!=0;
#else
""", """    return !rr_nes_same_path(a,b);
#else
""")
    saves = replace_once(saves, """    bool distinct=x && y && strcmp(x,y)!=0;
#endif
    free(x);free(y);return distinct;
""", """    bool distinct=x && y && strcmp(x,y)!=0;
    free(x);free(y);return distinct;
#endif
""")
    saves = replace_once(saves, """        ok=MoveFileExA(temporary,path,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)!=0;
""", """        ok=rr_nes_replace(temporary,path)!=0;
""")
    saves = replace_once(saves, """    if (fd>=0 && !ok) remove(temporary);
""", """#ifdef _WIN32
    if (fd>=0 && !ok) rr_nes_remove(temporary);
#else
    if (fd>=0 && !ok) remove(temporary);
#endif
""")
    # A save that another program holds at the start (native/save_read.h). The engine refused to start the game; it now tries again
    # for two seconds, shared by the two files, then plays without the save and leaves the file alone for the whole run. A file read
    # whole that is not this cartridge's (another size) stopped it too: it is set aside (save_set_aside.h), and the game saves again.
    saves = replace_once(saves, 'static bool save_load(const char *path, unsigned region)',
        '/* A save that another program holds at the start is left alone for the whole run (save_read.h). [cartridge, Datach] */\n'
        'static RrSaveHold save_hold[2];\n'
        'static unsigned save_start_tries=RR_SAVE_TRIES;\n'
        # Windows: a save that a game made before 1.15.7 left in a misspelled folder is looked for once (save_misspelled.h; a Game Boy game beside it could
        # have made that folder); one that cannot be copied now is a held one. A drive or a share that is gone is no « no save » (rr_save_opened).
        'static FILE *save_open_read(const void *path) {\n'
        '    wchar_t wide[32768];\n'
        '    const bool known=rr_from_utf8((const char *)path,wide,32768)!=0;\n'
        '    if (known && !rr_save_recover_wide(wide)) { errno=EACCES; return NULL; }\n'
        '    return rr_save_opened(rr_nes_fopen((const char *)path,"rb"),known ? wide : NULL);\n'
        '}\n'
        'unsigned rr_nes_saves_refused(void) { return save_hold[0].refused+save_hold[1].refused; }\n'
        'bool rr_nes_save_aside(void) { return save_hold[0].aside || save_hold[1].aside; }\n'
        'static bool save_put_aside(const char *path) { wchar_t wide[32768]; return rr_from_utf8(path,wide,32768) && rr_save_set_aside(wide); }\n'
        'static bool save_load(const char *path, unsigned region)')
    saves = replace_once(saves, """    FILE *f=fopen(path,"rb");
    if (!f) {
        if (errno==ENOENT) return true;
        fprintf(stderr,"cannot read save %s: %s\\n",path,strerror(errno)); return false;
    }
    uint8_t *buffer=(uint8_t *)malloc(n);
    bool ok=buffer && fread(buffer,1,n,f)==n && fgetc(f)==EOF && !ferror(f);
    fclose(f);
    if (ok) ok=cyc_nvram_import(region,buffer,n);
    free(buffer);
    if (!ok) fprintf(stderr,"invalid save %s: expected exactly %zu bytes\\n",path,n);
    return ok;
""", """    uint8_t *buffer; size_t size;
    RrSaveFound found=rr_save_read_by(save_open_read,path,n,&save_start_tries,&buffer,&size);
    if (found==RR_SAVE_NONE) return true;
    if (found==RR_SAVE_READ && (size!=n || !cyc_nvram_import(region,buffer,n))) {
        free(buffer);
        fprintf(stderr,"invalid save %s: expected exactly %zu bytes\\n",path,n);
        save_hold[region].aside=save_put_aside(path);
        if (save_hold[region].aside) {
            fprintf(stderr,"it is set aside beside its place (.unusable-N), the game starts without it\\n");
            return true;
        }
        found=RR_SAVE_HELD;                        /* it cannot be moved: the next save would replace it */
    }
    if (found==RR_SAVE_HELD) {
        save_hold[region].held=true; save_hold[region].refused++;
        fprintf(stderr,"the save %s is held by another program: it is left alone, nothing is saved in this run\\n",path);
        return true;
    }
    free(buffer);
    return true;
""")
    saves = replace_once(saves, '    bool ok=cyc_nvram_export(region,buffer,n);\n    int fd=-1;',
        # A guest of a multiplayer session plays on the host's save and writes none of its own.
        '    if (rr_nes_saves_blocked()) { free(buffer); free(temporary); return true; }\n'
        # Nor does a run whose save another program held at the start: whatever became of the file since, it is left alone.
        '    if (save_hold[region].held) { free(buffer); free(temporary); return true; }\n'
        '    bool ok=cyc_nvram_export(region,buffer,n);\n'
        '    if (ok && retro_auto_save && region == 0 && retro_initial_save &&\n'
        '        n == retro_initial_size && memcmp(buffer,retro_initial_save,n) == 0) {\n'
        '        free(buffer); free(temporary); return true;\n'
        '    }\n'
        '    if (ok && retro_auto_save && region == 0) {\n'
        '        wchar_t dir[32768];\n'
        '        if(rr_from_utf8(retro_games_dir,dir,32768)) { rr_mkdir(dir);\n'
        '            if(!rr_wide_append(dir,32768,RR_SLASH_W L"games"))rr_mkdir(dir); }\n'
        '    }\n'
        '    int fd=-1;')
    return saves


def prepare_host(project: Path, engine: Path, rom_sha256: str, title: str,
                 *, standard: str = 'ntsc', zapper: bool = False, mapper: int | None = None, four_score: bool = False,
                 zapper_optional: bool = False, exact: bool = False) -> None:
    # exact: the reference machine, built without any of the fast paths (the conversion option RETRO_RECOMP_NES_EXACT=1).
    machine = prepare_machine(project, engine, fast_ppu=not exact, fast_audio=not exact, fast_mmc1=not exact, fast_apu=not exact)
    native = stage_native(project, ASSETS / 'native')
    kit = ' '.join(hostkit.stage(project, 'nes'))   # the player shell, below the project (docs/HOST_KIT.md)
    (project / 'retro_nes_config.h').write_text(
        f'#define RR_NES_ROM_SHA "{rom_sha256}"\n'
        f'#define RR_NES_STATE_NAME L"{slug(title)}-{rom_sha256[:12]}"\n', encoding='utf-8')
    host = (engine / 'runner/cyc/cyc_host.c').read_text(encoding='utf-8')
    host = host.replace('written at run time, not compilable', 'no matching compiled RAM guard')
    host = host.replace('RAM addresses also started an instruction this run (not seedable)',
                        'RAM addresses also started an interpreted instruction this run')
    host = replace_once(host, '    mf = fopen(path, "w");',
                        '    rr_nes_ram_trace_merge(path);\n    mf = fopen(path, "w");')
    host = replace_once(host, '        fclose(mf);\n    }\n    printf("miss-log:',
                        '        rr_nes_ram_trace_write(mf);\n        fclose(mf);\n    }\n    printf("miss-log:')
    host = replace_once(host, '        cyc_run_ram_opcodes = (uint8_t *)calloc(0x800 * 32, 1);',
                        '        cyc_run_ram_opcodes = (uint8_t *)calloc(0x800 * 32, 1);\n        rr_nes_ram_trace_enable();')
    host = replace_once(host, '#include "../../common/nes_cart.h"', '#include "nes_cart.h"')
    host = replace_once(host, '#include <string.h>',
        '#include <string.h>\n#include "platform_io.h"\n#include "save_read.h"\n#include "nes_open.h"\n#include "embedded_resources.h"\n#include "retro_nes.h"\n'
        'static char retro_save_dir[4096], retro_games_dir[4096], retro_save_file[4096];\n'
        'static int retro_auto_save;\nstatic uint8_t *retro_initial_save;\nstatic size_t retro_initial_size;')
    host = replace_once(host, 'static uint8_t *read_file(const char *path, size_t *size) {',
        'static const volatile char retro_marker[] = "[Retro-Recomp]";\n'
        f'static const volatile char retro_rom_sha256[] = "{rom_sha256}";\n'
        'static uint8_t *read_file(const char *path, size_t *size) {\n'
        '    if (retro_marker[0] != \'[\' || !retro_rom_sha256[0]) return NULL;\n'
        '    if (!strcmp(path, "@embedded")) {\n'
        '        size_t length=0; const void *bytes=rr_resource(103,&length);\n'
        '        uint8_t *copy = bytes ? (uint8_t *)malloc(length) : NULL;\n'
        '        if (copy) { memcpy(copy, bytes, length); *size = length; }\n'
        '        return copy;\n'
        '    }')
    host = replace_once(host, 'const char *rom_path = NULL, *hash_out = NULL,',
                              'const char *rom_path = "@embedded", *hash_out = NULL,')
    host = replace_once(host, "argv[i][0] != '-' && !rom_path", "argv[i][0] != '-' && !strcmp(rom_path, \"@embedded\")")
    host = replace_once(host, 'cyc_sdl_main(cyc_native_program_name ? cyc_native_program_name : rom_path, scale)',
        'cyc_sdl_main(' + json.dumps(title, ensure_ascii=False) + ', scale)')
    host = replace_once(host, '    if (!save_paths_distinct(save_file,datach_save)) {',
        '    if (!save_file && cyc_nvram_size(0)) {\n'
        '        wchar_t directory[32768];\n'
        '        if (rr_executable_directory(directory,32768) && rr_to_utf8(directory,retro_save_dir,sizeof(retro_save_dir))) {\n'
        '            snprintf(retro_games_dir, sizeof(retro_games_dir), "%s" RR_SLASH "datas", retro_save_dir);\n'
        '            snprintf(retro_save_file, sizeof(retro_save_file), "%s" RR_SLASH "games" RR_SLASH "' +
        slug(title) + '-' + rom_sha256[:12] + '.sav", retro_games_dir);\n'
        '            save_file = retro_save_file; retro_auto_save = 1;\n'
        '        }\n'
        '    }\n'
        '    if (!save_paths_distinct(save_file,datach_save)) {')
    host = replace_once(host, '    cyc_power_on((uint8_t)align);',
        '    cyc_power_on((uint8_t)align);\n'
        '    if (retro_auto_save) {\n'
        '        retro_initial_size = cyc_nvram_size(0);\n'
        '        retro_initial_save = (uint8_t *)malloc(retro_initial_size);\n'
        '        if (retro_initial_save) cyc_nvram_export(0, retro_initial_save, retro_initial_size);\n'
        '    }')
    # Headless hooks exercise the same codec and file I/O as F8/F9, including
    # resume in a fresh process. They never run during normal GUI startup.
    host = replace_once(host, '    if (!save_load(save_file,0) || !save_load(datach_save,1)) return 2;',
        '    retro_commit_file = save_file; retro_commit_datach = datach_save;\n'
        '    if (!save_load(save_file,0) || !save_load(datach_save,1)) return 2;')
    host = replace_once(host, 'int main(int argc, char **argv) {', SESSION_COMMIT + ARGUMENTS + '''
static bool retro_quick_file(const char *name, bool load) {
    wchar_t path[32768];
    if (!rr_from_utf8(name, path, 32768)) return false;
    return rr_nes_state_file(path, load);
}
int main(int argc, char **argv) {
#ifdef _WIN32
    argv = retro_arguments(&argc, argv);
#endif
    const char *quick_load = NULL, *quick_save = NULL;
    long quick_frame = -1;
''')
    host = replace_once(host, '        else if (!strcmp(argv[i], "--headless")) headless = true;', '''
        else if (!strcmp(argv[i], "--quick-load") && i + 1 < argc) quick_load = argv[++i], headless = true;
        else if (!strcmp(argv[i], "--quick-save") && i + 1 < argc) quick_save = argv[++i], headless = true;
        else if (!strcmp(argv[i], "--quick-save-frame") && i + 1 < argc) quick_frame = atol(argv[++i]);
        else if (!strcmp(argv[i], "--exact")) rr_nes_exact = true;   /* the reference machine: no deferred clock, no batching (retro_nes.h) */
        else if (!strcmp(argv[i], "--headless")) headless = true;''')
    host = '#define SDL_MAIN_HANDLED\n#include "runtime_feedback.h"\n' + host
    # The hash trace of a headless run also carries, for each frame, the hash of the rendered picture, the hash of the
    # frame's sound and whether any sample was not zero: the liveness of a route (G8) and the packed replay (G5) read them.
    # Asking for the trace turns the audio on (the samples are read and counted, and written only with --wav-out).
    host = replace_once(host, 'static void write_hash_line(FILE *f, long frame) {',
        'static uint64_t rr_frame_sound = 14695981039346656037ULL;\n'
        'static unsigned rr_frame_audible;\n'
        'static uint64_t rr_fnv(uint64_t hash, const void *data, size_t size) {\n'
        '    for (const unsigned char *p = (const unsigned char *)data; size--; p++) hash = (hash ^ *p) * 1099511628211ULL;\n'
        '    return hash;\n'
        '}\n'
        'static void write_hash_line(FILE *f, long frame) {')
    host = replace_once(host, '"hw=%016llX\\n",', '"hw=%016llX pic=%016llX snd=%016llX aud=%u\\n",')
    host = replace_once(host, '            (unsigned long long)cyc_hw_state_hash());\n}',
        '            (unsigned long long)cyc_hw_state_hash(),\n'
        '            (unsigned long long)rr_fnv(14695981039346656037ULL, cyc_frame_index(), 256 * 240 * sizeof(uint16_t)),\n'
        '            (unsigned long long)rr_frame_sound, rr_frame_audible);\n}')
    host = replace_once(host, '    if (wav_out) {\n        if (!cyc_audio_enable(WAV_RATE)) {',
                        '    if (wav_out || hash_out) {\n        if (!cyc_audio_enable(WAV_RATE)) {')
    host = replace_once(host, '        } else if ((wav_f = fopen(wav_out, "wb")) != NULL) {',
                        '        } else if (wav_out && (wav_f = fopen(wav_out, "wb")) != NULL) {')
    host = replace_once(host, """        if (hash_f) write_hash_line(hash_f, frame);
        if (wav_f) {
            int16_t pcm[4096];
            size_t n;
            while ((n = cyc_audio_read(pcm, 4096)) > 0) {
                fwrite(pcm, sizeof(int16_t), n, wav_f);
                wav_samples += (uint32_t)n;
            }
        }""", """        rr_frame_sound = 14695981039346656037ULL;
        rr_frame_audible = 0;
        if (hash_f || wav_f) {
            int16_t pcm[4096];
            size_t n;
            while ((n = cyc_audio_read(pcm, 4096)) > 0) {
                rr_frame_sound = rr_fnv(rr_frame_sound, pcm, n * sizeof(int16_t));
                for (size_t i = 0; i < n && !rr_frame_audible; i++) rr_frame_audible = pcm[i] != 0;
                if (wav_f) fwrite(pcm, sizeof(int16_t), n, wav_f);
                wav_samples += (uint32_t)n;
            }
        }
        if (hash_f) write_hash_line(hash_f, frame);""")
    host = replace_once(host, '    AccCoinDriver drv;', '''
    rr_feedback_start(!headless && cyc_run_native);
    if (quick_load && !retro_quick_file(quick_load, true)) {
        fprintf(stderr, "Quick state load failed\\n"); return 2;
    }
    AccCoinDriver drv;''')
    host = replace_once(host, '        frame++;', '''
        if (quick_save && frame == quick_frame && !retro_quick_file(quick_save, false)) {
            fprintf(stderr, "Quick state save failed\\n"); return 2;
        }
        frame++;''')
    (project / 'cyc_host.c').write_text(open_by_utf8(host), encoding='utf-8')
    saves = adapt_saves((engine / 'runner/cyc/cyc_save.inc').read_text(encoding='utf-8'))
    # retro_games_dir holds <exe>/datas; game saves live in its games child.
    (project / 'cyc_save.inc').write_text(saves, encoding='utf-8')
    shutil.copy2(engine / 'common/nes_cart.h', project / 'nes_cart.h')
    shutil.copy2(engine / 'common/nes_known_dumps.inc', project / 'nes_known_dumps.inc')
    cmake = f'''cmake_minimum_required(VERSION 3.20)
project(RetroRecompNES C)
set(NESRECOMP_CYC_DIR "{machine.as_posix()}")
set(RETRO_NATIVE_DIR "{native.as_posix()}")
include("${{NESRECOMP_CYC_DIR}}/cyc.cmake")
include("${{CMAKE_CURRENT_SOURCE_DIR}}/cycle/sources.cmake")
list(REMOVE_ITEM NESRECOMP_CYC_SOURCES "${{NESRECOMP_CYC_DIR}}/cyc_host.c")
add_library(nes_hardware OBJECT ${{NESRECOMP_CYC_SOURCES}})
target_include_directories(nes_hardware PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} ${{RETRO_NATIVE_DIR}} "${{CMAKE_CURRENT_SOURCE_DIR}}")
target_compile_features(nes_hardware PRIVATE c_std_11)
target_compile_definitions(nes_hardware PRIVATE _CRT_SECURE_NO_WARNINGS CYC_WITH_SDL
    RR_NES_PAL={int(standard == 'pal')} RR_NES_ZAPPER={int(zapper)} RR_NES_ZAPPER_OPTIONAL={int(zapper_optional)} RR_NES_FOUR_SCORE={int(four_score)})
add_executable(game $<TARGET_OBJECTS:nes_hardware> ${{CYC_PROJECT_SOURCES}}
    cyc_host.c {kit}
    ${{RETRO_NATIVE_DIR}}/nes_state.c
    ${{RETRO_NATIVE_DIR}}/retro_menu.c ${{RETRO_NATIVE_DIR}}/platform_io.c ${{RETRO_NATIVE_DIR}}/save_set_aside.c)
if(WIN32)
    target_sources(game PRIVATE game_resources.rc)
    target_link_libraries(game PRIVATE gdi32 shell32)
else()
    enable_language(ASM)
    target_sources(game PRIVATE embedded_resources.c embedded_resources.S)
endif()
target_include_directories(game PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} ${{RETRO_NATIVE_DIR}} "${{CMAKE_CURRENT_SOURCE_DIR}}")
target_link_libraries(game PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})
target_compile_features(game PRIVATE c_std_11)
target_compile_definitions(game PRIVATE _CRT_SECURE_NO_WARNINGS CYC_WITH_SDL)
target_compile_definitions(game PRIVATE [[RR_RECOMP_VERSION="{__version__}"]])
target_compile_definitions(game PRIVATE RR_NES_PAL={int(standard == 'pal')} RR_NES_ZAPPER={int(zapper)} RR_NES_ZAPPER_OPTIONAL={int(zapper_optional)} RR_NES_FOUR_SCORE={int(four_score)})
if(MSVC)
    target_compile_options(game PRIVATE /bigobj /utf-8)
    target_compile_options(nes_hardware PRIVATE /bigobj /utf-8)
    set_property(TARGET game nes_hardware PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
    target_link_options(game PRIVATE /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup)
    # Whole-program code generation for the small machine core only: its
    # per-cycle CPU/APU/mapper calls inline; generated 6502 code links as is.
    target_compile_options(nes_hardware PRIVATE $<$<CONFIG:Release>:/GL>)
    target_link_options(game PRIVATE $<$<CONFIG:Release>:/LTCG>)
endif()
if(CMAKE_C_COMPILER_ID STREQUAL "Clang")
    # Retro-Anvil's clang (llvm-mingw on Windows, Zig on Linux since 1.15.2). The same split as /GL and /LTCG above: only the
    # machine core is built for link-time optimization, the generated 6502 code stays native.
    if(WIN32)
        target_link_options(game PRIVATE -mwindows)
    endif()
    target_compile_options(nes_hardware PRIVATE $<$<CONFIG:Release>:-flto>)
    target_link_options(game PRIVATE $<$<CONFIG:Release>:-flto>)
endif()
find_package(SDL2 CONFIG REQUIRED)
target_link_libraries(game PRIVATE SDL2::SDL2)
# The game's symbol table, stripped after the link: nothing reads it at run time (MSVC keeps symbols in a PDB already).
# Super Mario Bros. on Linux: about 350 KB of the executable; the code is unchanged.
if(NOT MSVC AND CMAKE_STRIP)
    add_custom_command(TARGET game POST_BUILD COMMAND "${{CMAKE_STRIP}}" --strip-all "$<TARGET_FILE:game>" VERBATIM)
endif()

# GCC's default separate-object build is too costly on smaller Linux CPUs.
# Profile hardware through native execution without linking the full program
# twice with LTO. Only the final native game uses the whole-program link.
set(RR_NES_PGO_AVAILABLE FALSE CACHE INTERNAL "Hardware profile support" FORCE)
set(RR_NES_PROFILE_MODE "" CACHE STRING "Private hardware profile mode")
set(RR_NES_PROFILE_DIR "" CACHE PATH "Private hardware profile directory")
if(UNIX AND CMAKE_C_COMPILER_ID STREQUAL "GNU")
    include(CheckIPOSupported)
    check_ipo_supported(RESULT _rr_ipo LANGUAGES C)
    add_library(nes_training_code OBJECT EXCLUDE_FROM_ALL ${{CYC_PROJECT_SOURCES}})
    target_include_directories(nes_training_code PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} ${{RETRO_NATIVE_DIR}} "${{CMAKE_CURRENT_SOURCE_DIR}}")
    target_compile_features(nes_training_code PRIVATE c_std_11)
    target_compile_definitions(nes_training_code PRIVATE RR_NES_PAL={int(standard == 'pal')} RR_NES_ZAPPER={int(zapper)} RR_NES_ZAPPER_OPTIONAL={int(zapper_optional)} RR_NES_FOUR_SCORE={int(four_score)})
    set_property(TARGET nes_training_code PROPERTY INTERPROCEDURAL_OPTIMIZATION FALSE)
    add_executable(nes_profile EXCLUDE_FROM_ALL $<TARGET_OBJECTS:nes_hardware> $<TARGET_OBJECTS:nes_training_code>
        "${{NESRECOMP_CYC_DIR}}/cyc_host.c"
        "${{RETRO_NATIVE_DIR}}/platform_io.c")
    target_include_directories(nes_profile PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} ${{RETRO_NATIVE_DIR}} "${{CMAKE_CURRENT_SOURCE_DIR}}")
    target_link_libraries(nes_profile PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})
    if(_rr_ipo)
        set_property(TARGET nes_hardware game nes_profile PROPERTY INTERPROCEDURAL_OPTIMIZATION TRUE)
        target_link_options(game PRIVATE -flto=2)
        target_link_options(nes_profile PRIVATE -flto=2)
    endif()
    set(RR_NES_PGO_AVAILABLE TRUE CACHE INTERNAL "Hardware profile support" FORCE)
    if(RR_NES_PROFILE_MODE STREQUAL "generate")
        set_property(SOURCE ${{NESRECOMP_CYC_SOURCES}} APPEND PROPERTY COMPILE_OPTIONS "-fprofile-generate=${{RR_NES_PROFILE_DIR}}")
        target_link_options(nes_profile PRIVATE "-fprofile-generate=${{RR_NES_PROFILE_DIR}}")
    elseif(RR_NES_PROFILE_MODE STREQUAL "use")
        set_property(SOURCE ${{NESRECOMP_CYC_SOURCES}} APPEND PROPERTY COMPILE_OPTIONS "-fprofile-use=${{RR_NES_PROFILE_DIR}}" -fprofile-partial-training)
        target_link_options(game PRIVATE "-fprofile-use=${{RR_NES_PROFILE_DIR}}")
    endif()
endif()

# Retro-Anvil's clang (Windows llvm-mingw; Linux Zig since 1.15.2): a clang instrumentation profile of the machine core, trained on this game at conversion time
# (nes_optimization.py). Only nes_hardware is instrumented and profiled; the generated 6502 code stays in ordinary objects, so
# a profile never changes what the game computes, only how the same C is laid out and inlined. A function the training run
# never reached, or whose body differs, is compiled without profile data. The two link and compile options keep the bytes of
# two builds of the same inputs equal (lld's call-graph ordering and the COFF time stamp follow the profile otherwise).
set(RR_NES_PROFILE_DATA "" CACHE FILEPATH "Merged clang profile of this project")
option(RR_NES_CLANG_PGO "Clang instrumentation profile of the machine core (Retro-Anvil)" OFF)
if(RR_NES_CLANG_PGO AND CMAKE_C_COMPILER_ID STREQUAL "Clang")
    set(RR_NES_PGO_AVAILABLE TRUE CACHE INTERNAL "Hardware profile support" FORCE)
    if(RR_NES_PROFILE_MODE STREQUAL "generate")
        target_compile_options(nes_hardware PRIVATE "-fprofile-instr-generate=${{RR_NES_PROFILE_DIR}}/rr-%p.profraw")
        target_link_options(game PRIVATE "-fprofile-instr-generate=${{RR_NES_PROFILE_DIR}}/rr-%p.profraw")
    elseif(RR_NES_PROFILE_MODE STREQUAL "use")
        target_compile_options(nes_hardware PRIVATE "-fprofile-instr-use=${{RR_NES_PROFILE_DATA}}"
                               -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date)
    endif()
    if(WIN32)
        target_link_options(game PRIVATE -Wl,--Xlink=/call-graph-profile-sort:no)
        target_compile_options(game PRIVATE -mno-incremental-linker-compatible)
        target_compile_options(nes_hardware PRIVATE -mno-incremental-linker-compatible)
    endif()
endif()
'''
    if mapper is not None:
        if not 0 <= mapper <= 4095:
            raise ValueError('Invalid compiled NES mapper identity.')
        # The cartridge's mapper number is fixed at load, and the loader refuses any other: the engine reads it
        # as a constant, whatever the compiler (it was GNU C on Linux only before 1.6.5).
        cmake += f'''set_property(SOURCE ${{NESRECOMP_CYC_SOURCES}} APPEND PROPERTY COMPILE_DEFINITIONS RR_NES_STATIC_MAPPER={mapper})
'''
    (project / 'CMakeLists.txt').write_text(cmake, encoding='utf-8')
    from .feedback import stage
    stage(project, 'nes', rom_sha256, cmake=False)
