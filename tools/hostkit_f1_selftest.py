"""The F1 page of every machine's real adapter, ROM-free (docs/HOST_KIT.md D66, tools/hostkit_f1/page.c says what is checked).

    python -B tools/hostkit_f1_selftest.py [--output DIR] [--machine ID...] [--shots DIR] [--deps DIR]

Each adapter is compiled as it is, with the few lines a game's project writes for it, beside the kit's shell. The machine itself is not there:
whatever the adapter asks of its engine is a stub that answers 0, made from the object's own list of missing functions. For each machine, in the
five game languages:

* every row is measured at every position of the page: none is wider than its place;
* the page has its four sections and the twelve function keys, in order;
* a function key is named where the adapter answers to it, and dim where nothing does (the adapter's own key hook is read for that);
* no text is missing from the catalogue, none is twice in a section.

`--shots DIR` also draws each page: <machine>-<language>-first.bmp and -whole.bmp. Needs the C toolchain and the pinned static SDL2; a machine whose
engine headers are not in `.deps` is left out and named. Hidden windows only.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LANGUAGES = ('en', 'fr', 'it', 'es', 'de')
KIT = ROOT / 'native/hostkit'
ADAPTERS = KIT / 'adapters'

GUNS = '#define RR16_GUN {gun}\n#define RR16_GUNS 1\n#define RR16_GUN_OPTIONAL 0\n#define RR16_GUN_X_OFFSET 0\n#define RR16_GUN_Y_OFFSET 0\n'
STATE = {'retro16_state_config.h': '#define RR16_STATE_SYSTEM "x"\n#define RR16_STATE_PAL 0\n#define RR16_STATE_ROM "x"\n#define RR16_STATE_ABI "x"\n#define RR16_STATE_NAME "x"\n'}
PADKEYS = 'tools/hostkit_padkeys/adapters.c'


class Machine:
    """One page: the adapter's source (or a text that includes it), the headers a project writes, its engine's folders below .deps, the answers
    of its engine that are not 0, and the keys past the kit's it must name."""
    def __init__(self, source, headers=(), deps=(), defines=(), answers=(), own={}, dim=(), words=(), folders=(), extra=''):
        self.source, self.headers, self.deps, self.defines = source, dict(headers), tuple(deps), tuple(defines)
        self.answers, self.own, self.dim, self.words, self.folders = dict(answers), own, tuple(dim), tuple(words), tuple(folders)
        self.extra = extra                                   # C beside the stubs: what a page asks its engine for and cannot do without


def console(name, **more):
    more['headers'] = {**STATE, **dict(more.get('headers', {}))}
    return Machine(ADAPTERS / f'rrhk_{name}.c', **{'folders': (f'{name}_machine',), **more})


COMPUTER_KEYS = {5: 'Fast loading', 11: 'Pause'}
LIBRETRO = ('geolith-libretro/deps/libretro-common/include',)


def computer(name, **more):
    from hostkit_padkeys_selftest import ADAPTERS as FOLDERS
    return Machine(ROOT / PADKEYS, defines=(f'PADKEYS_{name.upper()}', 'main=harness_main'), folders=('hostkit/adapters', *FOLDERS[name]), deps=LIBRETRO if name == 'atarist' else (), own=COMPUTER_KEYS, **more)


def game_boy(color: bool):
    """The Game Boy's adapter lives in the C++ platform of its patched engine: its table of controls and its rows of the page are taken from it, as they are."""
    text = (ADAPTERS / 'rrhk_gb.inc').read_text(encoding='utf-8')
    table = re.search(r'enum \{ RR_GB_UP,.*?\n\};\n', text, re.S).group()
    rows = re.search(r'static void rr_gb_help_rows\(.*\n', text).group()
    return Machine('#include <stdlib.h>\n#include "hostkit/hostkit.h"\n#include "retro_menu.h"\nstatic int g_palette_idx;\n'
                   f'static bool rr_gb_color_game(void) {{ return {str(color).lower()}; }}\n' + table + rows + '''
static int one(void) { return 1; }
static int wide(void) { return 160; }
static int high(void) { return 144; }
const RrhkMachine *rrhk_adapter(void) {
    static const RrhkMachine machine = {
        .ini_section = L"GameBoy", .console_name = "''' + ('Game Boy Color' if color else 'Game Boy') + '''", .table_players = 1, .players = one, .actions = rr_gb_actions,
        .action_count = RR_GB_ACTIONS, .up = RR_GB_UP, .down = RR_GB_DOWN, .left = RR_GB_LEFT, .right = RR_GB_RIGHT, .start = RR_GB_START, .max_width = 160, .max_height = 144,
        .visible_width = wide, .visible_height = high, .raster_height = high, .display_width = wide, .host_pause = RR_GB_PAUSE + 1, .help_rows = rr_gb_help_rows,
    };
    return &machine;
}
''', own={} if color else {5: 'Palette'})


MD = {'retro_gun_game.h': GUNS.format(gun=0), 'retro_md_game.h': '#define RR_MD_SIX_BUTTONS 1\n#define RR_MD_PLAYERS 2\n'}
MEGACD = '''#include <stddef.h>
enum { GVDP_MAX_WIDTH = 320, GVDP_MAX_HEIGHT = 480, SEGACD_BIOS_BYTES = 0x20000, SEGACD_BACKUP_BYTES = 0x2000 };
typedef struct { int none; } SegaCDNativeProgram;
typedef struct { int none; } SegaCDTOC;
typedef struct SegaCDMachine { uint32_t pixels[480][512]; unsigned width, height; struct { uint8_t backup[SEGACD_BACKUP_BYTES]; } devices; } SegaCDMachine;
typedef int (*SegaCDReadSector)(void *, uint32_t, uint8_t *);
'''
ARCADE = '''#include "arcade_board.h"
const ArcadeGame arcade_game = {.set = "x", .title = "x", .players = 2};
static int no_cpu(ArcadeCpu *out) { (void)out; return 0; }
static const ArcadeBoard board = {.name = "Konami 68000", .ini_section = L"Konami", .cpus = no_cpu};
const ArcadeBoard *arcade_machine(void) { return &board; }
'''
BANKED = '#include <stdbool.h>\n#include <stdint.h>\n#include <string.h>\n#include <SDL.h>\n'


def sega_32x() -> str:
    """The Mega Drive's adapter as a 32X game's project holds it."""
    from retrorecomp.s32x_patch import adapter
    return adapter((ADAPTERS / 'rrhk_md.c').read_text(encoding='utf-8'))


HOME = tuple(' -> '.join(names) for names in (('Arcade', 'Home'), ('Home', 'Arcade')))     # the Neo Geo's own group words, the same in every language

MACHINES = {
    'md': console('md', defines=('RR16_MD=1',), headers=MD, deps=('segagenesisrecomp/runner', 'segagenesisrecomp/runner/include')),
    'md-menacer': console('md', defines=('RR16_MD=1',), headers={**MD, 'retro_gun_game.h': GUNS.format(gun=1)}, deps=('segagenesisrecomp/runner',), words=('Right click', 'Middle click')),
    's32x': Machine(sega_32x(), defines=('RR16_MD=1',), headers={**STATE, **MD}, deps=('segagenesisrecomp/runner', 'segagenesisrecomp/runner/include'),
                    folders=('s32x_machine', 'hostkit/adapters'), dim=(12,)),       # its program never starts the recorder (s32x_patch.probe)
    'snes': console('snes', headers={'retro_snes_game.h': '', 'retro_gun_game.h': GUNS.format(gun=0)}),
    'snes-scope': console('snes', headers={'retro_snes_game.h': '', 'retro_gun_game.h': GUNS.format(gun=3)}, words=('Right click', 'Middle click')),
    'ng': console('ng', defines=('RR16_NG=1',), headers={'ng_game.h': '', 'retro_gun_game.h': GUNS.format(gun=0)}, own={5: 'Enhanced', 11: 'AES: no BIOS'}),
    'ng-aes': console('ng', defines=('RR16_NG=1',), headers={'ng_game.h': '', 'retro_gun_game.h': GUNS.format(gun=0)}, answers={'rr_ng_aes_available': 1, 'rr_ng_aes': 1}, own={5: 'Enhanced', 11: 'AES -> Arcade'}),
    'ng-home': console('ng', defines=('RR16_NG=1',), headers={'ng_game.h': '', 'retro_gun_game.h': GUNS.format(gun=0)}, answers={'rr_ng_home_available': 1}, own={5: 'Enhanced', 11: HOME[0]}),
    'cps1': console('cps1', defines=('RR16_CPS1=1',), headers={'cps1_game.h': '#define RR_CPS1_SET "x"\n#define RR_CPS1_DIP_COUNT 0\n#define RR_CPS1_PLAYERS 2\n#define RR_CPS1_TITLE "x"\n#define RR_CPS1_VERSION "x"\n#define RR_CPS1_ROTATION 0\n', 'retro_gun_game.h': GUNS.format(gun=0)}),
    'arcade': console('arcade', folders=('arcade_player',), extra=ARCADE),
    'nes': console('nes', headers={'retro_nes.h': '#define RR_NES_ZAPPER 0\n#define RR_NES_FOUR_SCORE 0\n#define RR_NES_ZAPPER_OPTIONAL 0\n#define RR_FRAME_SECONDS (1.0/60)\n'},
                   deps=('nesrecomp/runner/cyc',), own={5: 'Less flicker'}),
    'sms': console('sms', headers={'embedded_rom.h': 'extern const char sms_game_slug[], sms_game_title[];\nextern int sms_light_phaser, sms_light_phaser_trigger_p2;\n', 'icon.h': '', 'embedded_icon.h': '#include <stddef.h>\nstatic const unsigned char rr_icon_data[1];\nstatic const size_t rr_icon_size;\n'}, deps=('smsggrecomp/runner', 'smsggrecomp/runner/include'), own={5: 'Less flicker'}),
    'gg': console('sms', headers={'embedded_rom.h': 'extern const char sms_game_slug[], sms_game_title[];\nextern int sms_light_phaser, sms_light_phaser_trigger_p2;\n', 'icon.h': '', 'embedded_icon.h': '#include <stddef.h>\nstatic const unsigned char rr_icon_data[1];\nstatic const size_t rr_icon_size;\n'}, deps=('smsggrecomp/runner', 'smsggrecomp/runner/include'), defines=('RETRO_GAME_GEAR',), own={5: 'Less flicker'}),
    'gba': console('gba', dim=(12,)),            # its games record no play: F12 changes nothing (docs/RUNTIME_FEEDBACK.md)
    'n64': Machine(ROOT / 'native/n64_machine/n64_player.c', folders=('n64_machine',), defines=('main=player_main', 'RR_N64_WINDOWED'), dim=(12,)),       # built without its recorder here
    'pce': console('pce', headers={'pce_game.h': '#include "pce_machine.h"\n#define RR_PCE_TITLE "x"\n#define RR_PCE_VERSION "x"\n#define RR_PCE_BOARD PCE_BOARD_BASE\n'
                                                 '#define RR_PCE_COPIER_HEADER 0\n#define RR_PCE_BIT_REVERSED 0\n#define RR_PCE_PAD_BUTTONS 2\n#define RR_PCE_MULTITAP 1\n#define RR_PCE_PLAYERS 2\n'}),
    'pcecd': console('pcecd', dim=(12,), folders=('pce_machine', 'pcecd_machine'), headers={'pce_game.h': '#include "pce_machine.h"\n#define RR_PCE_TITLE "x"\n#define RR_PCE_VERSION "x"\n#define RR_PCE_BOARD PCE_BOARD_BASE\n'
                                                     '#define RR_PCE_PAD_BUTTONS 2\n#define RR_PCE_MULTITAP 1\n#define RR_PCE_PLAYERS 2\n'}),
    'psx': console('psx', headers={'psx_game.h': '#define RR_PSX_TITLE "x"\n#define RR_PSX_VERSION "x"\n#define RR_PSX_FPS 59.94\n#define RR_PSX_GUN1 0\n#define RR_PSX_GUN2 0\n#define RR_PSX_GUN_CHOICE 0\n'}),
    'megacd': console('megacd', defines=('RR16_MD=1',), headers={**MD, 'machine.h': MEGACD, 'retro_gun_game.h': GUNS.format(gun=0), 'megacd_game.h': '#include "megacd_machine.h"\n#define RR_MEGACD_TITLE "x"\n#define RR_MEGACD_VERSION "x"\n'
                                                                                                  '#define RR_MEGACD_ZONE 0\n#define RR_MEGACD_SIX_BUTTONS 0\n'}),
    'cdi': console('cdi', headers={'cdi.h': 'enum { CDI_SCREEN_W = 768, CDI_SCREEN_H = 560, CDI_CLOCK = 30000000, CDI_AUDIO_RATE = 37800 };\n', 'cdi_game.h': '#define RR_CDI_TITLE "x"\n#define RR_CDI_VERSION "x"\n#define RR_CDI_PAL 0\n#define RR_CDI_HELP_HOTEL_MARIO\n'}),
    'cd32': console('cd32', own=COMPUTER_KEYS),             # its page and the CDTV's are the common rrhk_amiga_cd.inc
    'cdtv': console('cdtv', words=('Middle click',), own=COMPUTER_KEYS),
    'saturn': console('saturn', dim=(12,), headers={'saturnllr/machine.h': 'typedef struct SaturnMachine SaturnMachine;\ntypedef enum { SATURN_TEXTURE_NEAREST } SaturnTextureFilter;\n'
              'typedef struct { unsigned points; bool halve; SaturnTextureFilter filter; } SaturnFinePicture;\nenum { ' + ', '.join(f'SATURN_PAD_{part} = {1 << n}' for n, part in enumerate('A B C X Y Z L R START UP DOWN LEFT RIGHT'.split())) + ' };\n'}),
    'coleco': Machine(BANKED + '#include "coleco_machine.h"\nstatic uint64_t banked_fallback_steps;\nsize_t cv_snap_bound(void); size_t cv_snap_save(void *, size_t); bool cv_snap_load(const void *, size_t); uint64_t cv_snap_digest(void);\n#include "hostkit/adapters/rrhk_coleco.inc"\n', dim=(12,), folders=('coleco_machine', 'tms9918', 'sn76489'), own={5: 'Less flicker'}),
    'sg1000': Machine(BANKED + '#include "sg1000_machine.h"\nstatic uint64_t banked_fallback_steps;\nsize_t sg_snap_bound(void); size_t sg_snap_save(void *, size_t); bool sg_snap_load(const void *, size_t); uint64_t sg_snap_digest(void);\n#include "hostkit/adapters/rrhk_sg1000.inc"\n', dim=(12,), folders=('sg1000_machine', 'tms9918', 'sn76489'), own={5: 'Less flicker'}),
    'amiga': computer('amiga'), 'atarist': computer('atarist'), 'msx': computer('msx'),
    'cpc': computer('cpc'), 'zxs': computer('zxs', dim=(12,)), 'c64': computer('c64'),
    'x68k': Machine('#include <SDL.h>\n#define main rr_unused_frontend_main\n#include "x68000_reference/reference_host.c"\n#undef main\n', defines=('SDL_MAIN_HANDLED',), folders=('x68000_reference', 'x68000_machine'),
                    deps=LIBRETRO, own=COMPUTER_KEYS),
    'gb': game_boy(False), 'gbc': game_boy(True),
}


def ready() -> str | None:
    """Why the check cannot run here (no compiler, no SDL build), or None."""
    from hostkit_capabilities_selftest import ready as kit_ready
    return kit_ready()


class Build:
    def __init__(self, out: Path, deps: Path):
        from retrorecomp.platforms import sdl_install
        from retrorecomp.toolchain import tools_directory
        self.out, self.deps = out, deps
        self.sdl = Path(sdl_install())
        folder = tools_directory() / 'llvm-mingw/bin'
        self.compiler = str(folder / 'x86_64-w64-mingw32-clang.exe') if os.name == 'nt' else 'clang'
        self.env = dict(os.environ, PATH=str(folder) + os.pathsep + os.environ['PATH'])

    def run(self, command, **more):
        flags = {'creationflags': 0x08004000} if os.name == 'nt' else {}        # no window, below normal priority
        return subprocess.run([str(part) for part in command], capture_output=True, text=True, encoding='utf-8', errors='replace', env=self.env, **flags, **more)

    def compile(self, source: Path, target: Path, extra=()) -> str:
        """The compiler's errors, empty when it built."""
        result = self.run([self.compiler, '-O1', '-std=gnu11', '-w', '-Wno-error=implicit-function-declaration', '-Wno-implicit-function-declaration', '-D_CRT_SECURE_NO_WARNINGS',
                           '-DSDL_GetKeyFromScancode=page_key', '-DSDL_GetScancodeFromKey=page_scancode',         # the keyboard of the page's choice (page.c)
                          
                           '-I', ROOT / 'native', '-I', self.sdl / 'include/SDL2', '-I', self.sdl / 'include', *extra, '-c', source, '-o', target])
        return '\n'.join(line for line in result.stderr.splitlines() if 'error' in line) or ('the compiler failed' if result.returncode else '')

    def kit(self) -> list[Path]:
        from retrorecomp import hostkit
        objects = []
        for name in [*(f'native/hostkit/{part}' for part in hostkit.SHELL), 'native/platform_io.c', 'native/retro_menu.c', 'tools/hostkit_f1/page.c']:
            objects.append(self.out / (Path(name).stem + '.o'))
            errors = self.compile(ROOT / name, objects[-1])
            assert not errors, f'{name}: {errors}'
        return objects

    def page(self, name: str, machine: Machine, kit: list[Path]) -> Path | str:
        folder = self.out / name
        folder.mkdir(parents=True, exist_ok=True)
        missing = [part for part in machine.deps if not (self.deps / part).is_dir()]
        source = machine.source
        if isinstance(source, str):
            source = folder / 'adapter.c'
            source.write_text(machine.source, encoding='utf-8')
        for header, text in machine.headers.items():
            (folder / header).parent.mkdir(exist_ok=True)
            (folder / header).write_text('#pragma once\n' + text, encoding='utf-8')
        includes = [part for path in [folder, *(ROOT / 'native' / part for part in machine.folders), *(self.deps / part for part in machine.deps)] for part in ('-I', path)]
        options = [*includes, *(f'-D{define}' for define in machine.defines)]
        errors = self.compile(source, folder / 'adapter.o', options)
        if errors:
            return (f'no {missing}: ' if missing else '') + errors
        program = folder / ('page.exe' if os.name == 'nt' else 'page')
        libraries = ['-lSDL2'] + (['-lm', '-lkernel32', '-luser32', '-lgdi32', '-lwinmm', '-limm32', '-lole32', '-loleaut32', '-lversion', '-luuid', '-ladvapi32', '-lsetupapi', '-lshell32', '-ldinput8'] if os.name == 'nt' else ['-lm', '-ldl', '-lpthread'])
        objects = [folder / 'adapter.o']
        if machine.extra:
            (folder / 'extra.c').write_text(machine.extra, encoding='utf-8')
            objects.append(folder / 'extra.o')
            errors = self.compile(folder / 'extra.c', objects[-1], options)
            if errors:
                return errors
        link = [self.compiler, '-o', program, *objects, *kit, '-L', self.sdl / 'lib', *libraries]
        answers = {'rr_feedback_label': '"F12 Record fallback hints: OFF"', 'rr_feedback_toggle': 0 if 12 in machine.dim else 'CALL', **machine.answers}
        functions = self.functions(source, options) | {'rr_feedback_start', 'rr_feedback_finish', 'rr_feedback_pending', 'rr_feedback_toggle'}
        names: set[str] = set()
        while (result := self.run([*link, folder / 'stubs.o'] if names else link)).returncode:       # a linker names twenty at a time
            more = set(re.findall(r'undefined (?:symbol|reference to)[:\s`\']*([A-Za-z_]\w*)', result.stderr)) - names
            if not more:
                return result.stderr[:900]
            names |= more
            # a page of zeroes stands for a missing variable, a function that answers for a missing function
            text = '#include <stdint.h>\n' + ''.join(
                f'int {n}(void) {{ static int on; return on = !on; }}\n' if answers.get(n) == 'CALL' else
                f'const char *{n}(void) {{ return {answers[n]}; }}\n' if isinstance(answers.get(n), str) else
                f'uint64_t {n}(void) {{ return {int(answers.get(n, 0))}; }}\n' if n in functions else f'uint64_t {n}[8192];\n' for n in sorted(names))
            (folder / 'stubs.c').write_text(text, encoding='utf-8')
            errors = self.compile(folder / 'stubs.c', folder / 'stubs.o')
            if errors:
                return errors
        return program

    def functions(self, source: Path, extra=()) -> set[str]:
        """The functions this source calls and does not have, from the compiler's own listing (an object file does not tell them from variables)."""
        listing = self.out / 'listing.ll'
        self.compile(source, listing, [*extra, '-S', '-emit-llvm'])
        return set(re.findall(r'^declare .*?@(\w+)\(', listing.read_text(encoding='utf-8'), re.M))

    def run_page(self, program: Path, *arguments, azerty: bool = False) -> subprocess.CompletedProcess:
        env = dict(self.env, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_JOYSTICK_HIDAPI='0', SDL_JOYSTICK_RAWINPUT='0', SDL_XINPUT_ENABLED='0',
                   SDL_JOYSTICK_WGI='0', SDL_DIRECTINPUT_ENABLED='0', RETRO_RECOMP_TESTING='1', **({'RR_F1_AZERTY': '1'} if azerty else {}))
        flags = {'creationflags': 0x08004000} if os.name == 'nt' else {}
        return subprocess.run([str(program), *map(str, arguments)], cwd=program.parent, env=env, capture_output=True, text=True, encoding='ascii', errors='replace', timeout=120, **flags)


CTRL, LETTER = 2, 16


def problems(name: str, machine: Machine, output: str, words: dict) -> list[str]:
    """What is wrong with the rows a page printed."""
    found = []
    rows = [line.split('\t') for line in output.splitlines() if not line.startswith('F2\t')]
    found += options(output)
    if any(line.startswith(f'F2\ten\t{57 + 12}:') for line in output.splitlines()) != any(row[6] == 'Fallback hints' for row in rows):
        found.append('the fallback hints are on one of F1 and F2 only')
    for language in LANGUAGES:
        page = [(int(section), int(key), int(how), int(action), cap, text) for code, section, key, how, action, cap, text in rows if code == language]
        keys = [row for row in page if row[0] == 0 and 58 <= row[1] <= 69 and not row[2] & 1]                # SDL's F1 to F12, Shift+F1 apart
        numbers = {row[1] - 57: row for row in keys}
        if sorted(numbers) != list(range(1, 13)) or len(keys) != 12:
            found.append(f'{language}: the function keys are {sorted(numbers)}')
            continue
        if {row[0] for row in page} != {0, 1, 2, 3}:
            found.append(f'{language}: the sections are {sorted({row[0] for row in page})}')
        for number, row in numbers.items():
            named = bool(row[5])
            if named != ((number in (1, 2, 3, 4, 6, 7, 8, 9, 10, 12) or number in machine.own) and number not in machine.dim):
                found.append(f'{language}: F{number} is {"named" if named else "dim"}: {row[5]!r}')
            if number in machine.own and named and language == 'en' and not row[5].startswith(machine.own[number]):
                found.append(f'F{number}: {row[5]!r} instead of {machine.own[number]!r}')
        for section in (1, 2):
            caps = [row[4] for row in page if row[0] == section and row[4]]
            found += [f'{language}: {cap} is twice in section {section}' for cap in sorted(set(caps)) if caps.count(cap) > 1]
        if any('?' in row[4] for row in page):
            found.append(f'{language}: a key has no name: {[row[4:] for row in page if "?" in row[4]]}')
    english = [row for row in rows if row[0] == 'en']
    for word in machine.words:
        if not any(row[5] == word for row in english):
            found.append(f'{word!r} is not on the page')
    # a text the same in every language, with a word in it, is one the catalogue does not know
    for at, row in enumerate(english):
        texts = {tuple(other[5:7]) for code in LANGUAGES for other in [[line for line in rows if line[0] == code][at]]} if all(
            len([line for line in rows if line[0] == code]) == len(english) for code in LANGUAGES) else {1, 2}
        control = row[1] == '3' and int(row[4]) > 0             # a control by the machine's own name for it: « Trigger A (M) »
        if len(texts) == 1 and row[6] and row[6] not in words and not control:
            found.append(f'not in the catalogue: {row[6]!r}')
    return found


def options(output: str) -> list[str]:
    """The rows of F2's list that one of the languages leaves in English: the name of a row, or its value."""
    pages: dict[str, dict[str, list]] = {language: {} for language in LANGUAGES}
    for line in output.splitlines():
        if line.startswith('F2\t'):
            _, language, key, text, note = line.split('\t')
            name, _, value = text.partition(':')
            pages[language][key] = [name.strip(), value.strip(), note]
    found = []
    for key, english in pages['en'].items():
        others = [pages[language].get(key) for language in LANGUAGES[1:]]
        if None in others:
            found.append(f'F2: the row {english[0]!r} is not in every language')
            continue
        # one word may be the same in one of them (« Volume »); the three that only the catalogue gives are never all English
        found += [f'F2, left in English: {part!r}' for at, part in enumerate(english)
                  if re.search('[a-z]{3}', part) and part not in SAME_OPTIONS and all(other[at] == part for other in others[1:])]
    return found


def catalogue() -> set[str]:
    import json
    french = json.loads((ROOT / 'assets/locales/fr.json').read_text(encoding='utf-8'))
    return {key for section, table in french.items() if section.startswith('runtime') for key in table}


SAME_OPTIONS = {'Auto', 'Amiga', 'Amiga CD32', 'Commodore CDTV', 'Atari ST', 'Amstrad CPC', 'Commodore 64'}
SAME = {'Tab', 'Menu', 'Scanlines', 'A', 'B', 'C', 'X', 'Y', 'Z', 'L', 'R', 'D', 'I', 'II', 'III', 'IV', 'V', 'VI', 'L1', 'R1', 'L2', 'R2', 'L3', 'R3', 'Select', 'Start', 'Run', 'Mode', 'Chat', 'Analog', 'Service', 'Triangle', 'Test', 'Arcade -> AES', 'AES -> Arcade', *HOME}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-f1-selftest')
    parser.add_argument('--machine', nargs='*', choices=sorted(MACHINES))
    parser.add_argument('--deps', type=Path, default=ROOT / '.deps')
    parser.add_argument('--shots', type=Path)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / 'tools'))
    why = ready()
    if why:
        print('SKIP:', why)
        return 0
    args.output.mkdir(parents=True, exist_ok=True)
    build, words, failed, left = Build(args.output.resolve(), args.deps.resolve()), catalogue() | SAME, 0, []
    kit = build.kit()
    for name in args.machine or MACHINES:
        machine = MACHINES[name]
        program = build.page(name, machine, kit)
        if isinstance(program, str):
            left.append(name)
            print(f'{"LEFT OUT" if "file not found" in program else "FAIL"} {name}: {program[:900]}')
            failed += 'file not found' not in program
            continue
        result = build.run_page(program, 'list')
        wrong = result.stderr.splitlines()[:40] if result.returncode else []
        if result.returncode in (0, 1):                  # 1: a text too wide, the rows are there
            wrong += problems(name, machine, result.stdout, words)
            taken = {int(number) for number in build.run_page(program, 'answers').stdout.split()}
            # a computer's F5 and F11 and the Game Boy's F5 are answered elsewhere: tests/test_f1_lines.py reads those
            if machine.own is not COMPUTER_KEYS and name != 'gb' and taken != set(machine.own):
                wrong.append(f'the adapter answers to F{sorted(taken)}, its rows name F{sorted(machine.own)}')
        french = build.run_page(program, 'list', azerty=True)        # the same page on a keyboard whose key under Esc has no sign the font draws
        wrong += [f'AZERTY: {line}' for line in (french.stderr.splitlines()[:40] if french.returncode else problems(name, machine, french.stdout, words))]
        (args.output / name / 'rows.txt').write_text(result.stdout, encoding='utf-8')
        failed += bool(wrong or result.returncode or french.returncode)
        print(f'{"FAIL" if wrong or result.returncode else "ok"} {name}: {sum(not line.startswith('F2') for line in result.stdout.splitlines()) // 5} rows' + (f' (exit {result.returncode})' if result.returncode else ''))
        for line in wrong[:60]:
            print('   ', line)
        if args.shots:
            args.shots.mkdir(parents=True, exist_ok=True)
            for number, language in enumerate(LANGUAGES):
                for kind in ('first', 'whole'):
                    shot = build.run_page(program, 'shot', args.shots.resolve() / f'{name}-{language}-{kind}.bmp', 1024, 768, number, kind)
                    if shot.returncode:
                        print('    no picture:', shot.returncode, shot.stderr[:200])
    print(f'{"FAIL" if failed else "PASS"}: {len(args.machine or MACHINES) - len(left)} pages' + (f', left out: {", ".join(left)}' if left else ''))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
