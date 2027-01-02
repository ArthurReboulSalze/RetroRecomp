"""The upstream repositories Retro-Recomp pins, declared per machine (docs/UPSTREAMS.md).

This module is data and a small reader; it imports nothing of the converter. Every machine of
`retrorecomp.systems.ALL_PROFILES` has an entry in `MACHINE_UPSTREAMS` (an empty tuple needs a reason in
`NO_UPSTREAM`), and the shared ones (SDL, the toolchain, the independent CPU vectors) are in `COMMON`.
An upstream used by several machines is defined once and listed under each of them, so `all_upstreams()`
returns it once, with all its consoles.

The pins themselves are NOT copied here: a `Pin` says where the code holds the revision (a module constant,
a dictionary entry, a key of a JSON fixture, or a submodule of another upstream) and `read_pin` reads it from
that place without importing anything (`ast`). `tools/check_upstreams.py` and `tests/test_upstreams.py` iterate
over this registry, so a new machine brings its rows by declaring its upstreams here.

This module is an interface module of `stamp_inputs`: no stamp hashes it, so declaring an upstream moves no
game, host or build stamp.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Pin:
    """Where the code fixes one revision.

    kind 'python'    -- a module constant holding a string: `file`, `name`;
    kind 'dict'      -- `name` is a dictionary of tuples: `key`, then the tuple `index`;
    kind 'json'      -- a key `name` of a JSON object in `file`;
    kind 'submodule' -- a submodule `path` of the parent upstream (the commit its pinned tree records).
    """
    kind: str
    file: str = ''
    name: str = ''
    key: str = ''
    index: int = 0
    path: str = ''

    @property
    def where(self) -> str:
        if self.kind == 'submodule':
            return f'submodule {self.path}'
        stem = self.file[:-3] if self.file.endswith('.py') else self.file
        if stem.startswith('retrorecomp/'):
            stem = stem[len('retrorecomp/'):]
        if self.kind == 'python':
            return f'{stem}.{self.name}'
        if self.kind == 'dict':
            return f"{stem}.{self.name}['{self.key}']"
        return f'{stem} ("{self.name}")'


@dataclass(frozen=True)
class Upstream:
    key: str                 # short name, unique
    repo: str                # GitHub owner/name
    branch: str              # default branch compared with the pin
    role: str                # engine, reference CPU, library, tool, test vectors...
    licence: str
    compiled: str            # what we actually compile or use from it
    pin: Pin
    also: tuple = ()         # other places that must hold the same revision
    checkout: str = ''       # folder of the pinned checkout under .deps (for submodule lookups)
    tag: str = ''            # version pins only: how a release tag is spelled ('v{}' or '{}')
    watch: tuple = ()        # files that matter when the whole repository is too large to follow
    parent: object = None    # a submodule: the Upstream whose tree records it
    shared_by: tuple = ()    # COMMON entries: the machines that use it ('*' for all)
    home: str = ''           # a project that is not on GitHub: its page (tools/check_upstreams.py then leaves it to a hand check)

    @property
    def is_version(self) -> bool:
        return bool(self.tag)

    @property
    def url(self) -> str:
        return self.home or f'https://github.com/{self.repo}'


def _py(file: str, name: str) -> Pin:
    return Pin('python', file, name)


# --- engines and runtimes, per machine ---------------------------------------------------------------------------
SMSGGRECOMP = Upstream(
    'smsggrecomp', 'mstan/smsggrecomp', 'main', 'Z80 recompiler and runner for the Master System and Game Gear',
    'no licence declared; noncommercial permission reported by the owner (THIRD_PARTY_NOTICES.md)',
    'recompiler (rebuilt with our patches) and runner glue; the engine is downloaded on first conversion',
    _py('retrorecomp/core.py', 'ENGINE_REV'), checkout='smsggrecomp')
Z80_RECOMP_CORE = Upstream(
    'z80-recomp-core', 'mstan/z80-recomp-core', 'main', 'Z80 decoder and runtime headers (submodule)',
    "PolyForm Noncommercial 1.0.0 at the pinned revision; also MIT on its author's own contributions (grant of 27 November 2026)", 'shared Z80 runtime headers and sources of the SMS/GG and Mega Drive engines',
    Pin('submodule', path='external/z80-recomp-core'), parent=SMSGGRECOMP)
GB_RECOMPILED = Upstream(
    'gb-recompiled', 'arcanite24/gb-recompiled', 'main', 'Game Boy recompiler and generated runtime', 'MIT',
    'compiler and runtime sources', _py('retrorecomp/gameboy.py', 'ENGINE_REV'), checkout='gb-recompiled')
NESRECOMP = Upstream(
    'nesrecomp', 'mstan/nesrecomp', 'master', 'NES recompiler and cycle runtime', 'PolyForm Noncommercial 1.0.0',
    'compiler and the cycle runtime under runner/cyc (with its vendored emu2413)',
    _py('retrorecomp/nes.py', 'ENGINE_REV'), checkout='nesrecomp')
SEGAGENESISRECOMP = Upstream(
    'segagenesisrecomp', 'mstan/segagenesisrecomp', 'master',
    'Mega Drive recompiler and runner; source of the 68000 instruction bodies of four machines',
    'PolyForm Noncommercial 1.0.0 plus retained vendor licences',
    'the recompiler, runner/ and m68k_interp.c (adapted by m68000.adapt_semantics for Mega Drive, Neo Geo, CPS-1, '
    'X68000); runner/cd is not used',
    Pin('dict', 'retrorecomp/engine_checkouts.py', 'REPOSITORIES', 'md', 1), checkout='segagenesisrecomp')
M68K_RECOMP_CORE = Upstream(
    'm68k-recomp-core', 'mstan/m68k-recomp-core', 'main', '68000 decoder (submodule of segagenesisrecomp)',
    "PolyForm Noncommercial 1.0.0; also MIT on its author's own contributions only (grant of 27 November 2026), third-party ones unchanged", 'common/m68k_decoder.h, read by the Mega Drive, Neo Geo, CPS-1 and X68000 generators and by the index of native steps of the Amiga',
    Pin('submodule', path='external/m68k-recomp-core'), parent=SEGAGENESISRECOMP)
RBENGINE = Upstream(
    'rbengine', 'RetroPortingToolKit/rbengine', 'main', 'rollback engine (submodule of segagenesisrecomp)', 'MIT',
    'nothing: initialised with the checkout, but only upstream\'s own tests link it',
    Pin('submodule', path='external/rbengine'), parent=SEGAGENESISRECOMP)
SEGACDRECOMP = Upstream(
    'segacdrecomp', 'mstan/segacdrecomp', 'main',
    'Mega-CD devices, the scheduler of its two 68000 and the interpreter (parts derived from ares, ISC)',
    'PolyForm Noncommercial 1.0.0, with the ISC notice of ares for the files that say so',
    'runner/cd (not machine.c, the standalone runner, the disc archive nor the BIOS services), adapted by retrorecomp/megacd_engine.py, fetched at the '
    'pin when a conversion needs it (no copy in the repository)',
    _py('retrorecomp/megacd_engine.py', 'SEGACD_REV'), checkout='segacdrecomp')
SEGACD_GENESIS = Upstream(
    'segagenesisrecomp-cd', 'mstan/segagenesisrecomp', 'master',
    'Mega-CD: the Genesis bus, VDP and sound the pinned segacdrecomp builds on (a later revision than the Mega Drive\'s)',
    'PolyForm Noncommercial 1.0.0 plus retained vendor licences', 'runner/video, runner/audio and runner/external of that revision',
    Pin('submodule', path='external/segagenesisrecomp'), parent=SEGACDRECOMP)
SEGACD_M68K = Upstream(
    'm68k-recomp-core-cd', 'mstan/m68k-recomp-core', 'main', 'Mega-CD: the 68000 core with contexts (two CPUs), decoder and timing table',
    'PolyForm Noncommercial 1.0.0; also MIT on its author\'s own contributions only (grant of 27 November 2026), third-party ones unchanged',
    'runtime/ and common/ of that revision', Pin('submodule', path='external/m68k-recomp-core'), parent=SEGACD_GENESIS)
SNESRECOMP = Upstream(
    'snesrecomp', 'RetroPortingToolKit/snesrecomp', 'main', 'Super Nintendo interpreter and runner',
    'PolyForm Noncommercial 1.0.0 plus MIT/ISC and other retained vendor licences',
    'the 65816 interpreter, SPC700/DSP core and runner/ (runtime and adapters); the analyser is not used',
    Pin('dict', 'retrorecomp/engine_checkouts.py', 'REPOSITORIES', 'snes', 1), checkout='snesrecomp')
PCENGINERECOMP = Upstream(
    'pcenginerecomp', 'rages4calm/pcenginerecomp', 'main',
    'PC Engine HuC6280 recompiler (Python analysis and emitter) and C++ runtime', 'MIT (with the BSD MAME opcode notice and '
    'the MIT PCECD_seek notice it carries: licenses/pcenginerecomp.md)',
    'the Python analysis and emitter and the C++ pce-runtime, fetched at the pin when a conversion needs them (no copy in the repository)',
    _py('retrorecomp/pce_conversion.py', 'ENGINE_REV'), checkout='pcenginerecomp')
LIBCHDR = Upstream(
    'libchdr', 'rtissera/libchdr', 'master',
    'CHD disc image reader: the decoder the engine loads by path, linked into a PC Engine CD game instead', 'BSD-3-Clause (LICENSE.txt), with its '
    'bundled LZMA SDK (public domain), miniz (MIT), zstd (BSD-3-Clause) and dr_flac (public domain or MIT-0)',
    'the library, fetched at the pin when a conversion needs it, built into the game (no copy in the repository)',
    _py('retrorecomp/pcecd_build.py', 'LIBCHDR_REV'), checkout='libchdr')
CDIPC = Upstream(
    'cdipc', 'vs-sr-dev/cdipc', 'main',
    'Philips CD-i machine (Mono-I player): SCC68070, on-chip devices, MCD212, CDIC, slave processor', 'MIT (LICENSE)',
    'the machine files of src/, adapted by retrorecomp/cdi_engine.py; not its disc containers and decoders, window, serial port, Digital Video '
    'cartridge and MPEG decoders; fetched at the pin when a conversion needs them (no copy in the repository)',
    _py('retrorecomp/cdi_engine.py', 'ENGINE_REV'), checkout='cdipc')
SATURN_ENGINE = Upstream(
    'saturnllr', 'mstan/saturnllr', 'main', 'Sega Saturn machine (experimental)', "PolyForm Noncommercial 1.0.0; used with its author's permission. "
    "Its submodules keep their own terms (its LICENSING.md, in the game's notices): recomp-presentation-core (MIT) gives the PNG writer of the "
    "check run's pictures; recomp-audio-core (MIT) is configured, not built (only the engine's own window links it)",
    'the whole machine, staged per conversion with our patches (retrorecomp/saturn_engine.py); cloned at the pin when a conversion needs it',
    _py('retrorecomp/saturn_engine.py', 'ENGINE_COMMIT'), checkout='saturnllr')
M68K_CORE_CDI = Upstream(
    'm68k-recomp-core-scc68070', 'mstan/m68k-recomp-core', 'main', 'CD-i: four OS-9 rules of the search for code', 'MIT for the files read (LICENSE-SCOPE.md)',
    'nothing: the rules of profiles/scc68070/function_finder.c are written again in retrorecomp/cdi_static.py', _py('retrorecomp/cdi_static.py', 'OS9_RULES_REV'))
SH2_CORE = Upstream(
    'sh2-recomp-core', 'mstan/sh2-recomp-core', 'main',
    'SH-2 decoder, operations, interpreter and the models of the SH7604 cache and on-chip registers (Sega 32X)', 'MIT (LICENSE, LICENSE-SCOPE.md)',
    'twenty-one files of include/ and src/ with their licence, fetched one by one at the pin, checked by SHA-256 and adapted by '
    'retrorecomp/sh2_core.py; not its code generators (no copy in the repository)',
    _py('retrorecomp/sh2_core.py', 'REVISION'))
BEETLE_PSX = Upstream(
    'beetle-psx-libretro', 'libretro/beetle-psx-libretro', 'master',
    'PlayStation machine (derived from Mednafen): R3000A interpreter, GTE, GPU software renderer, SPU, CD-ROM, MDEC, pads, cards',
    'GPL-2.0-or-later for the files that say so, GPL v2 for the rest: the game executable is GPL-2.0-only as a whole '
    '(licenses/beetle-psx.md); OpenBIOS inside is MIT',
    'the machine with its software renderer and, from 1.7.7, its Vulkan renderer (no EBOOT reader, no lightrec, no OpenGL renderer, '
    'no SPIRV-Cross, no HDR transform), fetched at the pin when a conversion needs it and compiled into the game (no copy in the '
    'repository)',
    _py('retrorecomp/psx_beetle.py', 'BEETLE_REV'), checkout='beetle-psx')
PSXRECOMP = Upstream(
    'psxrecomp', 'RetroPortingToolKit/psxrecomp', 'master', 'PlayStation, second core (experimental)',
    "PolyForm Noncommercial 1.0.0 with additional permissions (its LICENSE and PERMISSIONS.md); used with its author's permission",
    'its translators and its runtime, built from a checkout at the pin (retrorecomp/psxr_engine.py); nothing of it in the repository '
    '(our corrections are our own lines, placed by line number and digest); its docs/PROVENANCE.md names code that follows Beetle PSX and DuckStation, which its authors are replacing',
    _py('retrorecomp/psxr_engine.py', 'PSXRECOMP_REV'), checkout='psxrecomp')
VULKAN_HEADERS = Upstream(
    'Vulkan-Headers', 'KhronosGroup/Vulkan-Headers', 'main', 'the Vulkan C headers the PlayStation\'s Vulkan renderer compiles against',
    'Apache-2.0 OR MIT (taken under MIT: licenses/beetle-psx.md)',
    'include/vulkan/vulkan.h, vulkan_core.h, vk_platform.h and include/vk_video (declarations only), fetched at the pin when a '
    'conversion needs them (no copy in the repository)',
    _py('retrorecomp/psx_beetle.py', 'VULKAN_HEADERS_REV'), checkout='vulkan-headers')
GEOLITH = Upstream(
    'geolith-libretro', 'libretro/geolith-libretro', 'master',
    'Neo Geo hardware runtime; its Musashi 68000 is the reference CPU of Neo Geo, CPS-1 and X68000', 'BSD-3-Clause',
    'the Neo Geo machine, video and audio sources and src/m68k (Musashi)',
    _py('retrorecomp/neogeo_build.py', 'GEOLITH_REV'), checkout='geolith-libretro')
LITHOGEN = Upstream(
    'lithogen', 'carmiker/lithogen', 'master', 'Neo Geo cartridge layout and decryption knowledge', 'BSD-3-Clause',
    'the loader behind our ROM-free layout catalogue',
    _py('retrorecomp/neogeo_build.py', 'LITHOGEN_REV'), also=(_py('retrorecomp/neogeo_catalogue.py', 'LOADER'),),
    checkout='lithogen')
YMFM = Upstream(
    'ymfm', 'aaronsgiles/ymfm', 'main', 'YM2151 (OPM) emulation for CPS-1 and, for the Sega arcade boards, the YM3438 (OPN2C)', 'BSD-3-Clause',
    'ymfm.h, ymfm_fm.h, ymfm_fm.ipp, ymfm_opm.h, ymfm_opm.cpp, and ymfm_opn, ymfm_ssg and ymfm_adpcm for the YM3438',
    _py('retrorecomp/cps1_build.py', 'YMFM_REVISION'), also=(_py('retrorecomp/ym_opm.py', 'REVISION'), _py('retrorecomp/ym_opn.py', 'REVISION')), checkout='ymfm')
MAME = Upstream(
    'mame', 'mamedev/mame', 'master', 'CPS-1 board catalogue, Kabuki keys, QSound model, EEPROM and OKI MSM6295, adapted from the driver', 'BSD-3-Clause',
    'no code is built from the checkout; the ROM-free CPS-1 catalogue, the Kabuki decryption, the QSound and EEPROM models and the OKI model are adapted from it',
    _py('retrorecomp/cps1_catalogue.py', 'MAME_REVISION'), also=(_py('tools/mame_driver_parse.py', 'MAME_REVISION'), _py('retrorecomp/cps2_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/konami_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/gx400_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/mitchell_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/sys16_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/xboard_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/yboard_catalogue.py', 'MAME_REVISION'),
                                                               _py('retrorecomp/sys24_catalogue.py', 'MAME_REVISION')),
    watch=('src/mame/capcom/cps1.cpp', 'src/mame/capcom/cps1_v.cpp', 'src/mame/capcom/cps1.h',
           'src/mame/capcom/cps2.cpp', 'src/mame/capcom/cps2crypt.cpp',
           'src/devices/sound/okim6295.cpp', 'src/mame/capcom/kabuki.cpp', 'src/devices/sound/qsoundhle.cpp',
           'src/devices/sound/qsoundhle.h', 'src/devices/machine/eepromser.cpp', 'src/devices/machine/eeprom.cpp',
           'src/mame/konami/tmnt.cpp', 'src/mame/konami/tmnt2.cpp', 'src/mame/konami/xmen.cpp', 'src/mame/konami/rungun.cpp', 'src/mame/konami/nemesis.cpp', 'src/mame/konami/konamipt.h',
           'src/mame/sega/segas16a.cpp', 'src/mame/sega/segas16b.cpp', 'src/mame/sega/segas18.cpp', 'src/mame/sega/segaipt.h',
           'src/mame/sega/315_5296.cpp', 'src/devices/sound/rf5c68.cpp', 'src/devices/sound/upd7759.cpp'))
# The Sega System 32 reads MAME at a revision of its own (the catalogue was adapted from a later driver than the CPS-1's): the same
# repository, so the same row of docs/UPSTREAMS.md carries both pins; a distinct key keeps the two pins apart.
MAME_SYS32 = Upstream(
    'mame-sys32', 'mamedev/mame', 'master', 'Sega System 32 board catalogue (the driver) and the NEC V60 core (reference and counted fallback)',
    'BSD-3-Clause',
    'the ROM-free catalogue and the board model are adapted from the driver, the order of processors and timers from the scheduler; the V60 core of '
    'src/devices/cpu/v60 is fetched file by file, staged with anchored edits and compiled (retrorecomp/sys32_mame.py)',
    _py('retrorecomp/sys32_catalogue.py', 'MAME_REVISION'),
    watch=('src/mame/sega/segas32.cpp', 'src/mame/sega/segas32_v.cpp', 'src/mame/sega/segas32_m.cpp',
           'src/devices/cpu/v60/v60.cpp', 'src/devices/cpu/v60/op12.hxx'))
# The adapter of the Sega 32X is written here after three projects; no file of them is compiled.
ARES_S32X = Upstream(
    'ares-s32x', 'ares-emulator/ares', 'master', 'Sega 32X adapter: the registers, the video chip and the PWM our board follows', 'ISC',
    'nothing is compiled: native/s32x_machine/s32x_board.c follows ares/md/m32x, retrorecomp/s32x.py three facts of mia', _py('retrorecomp/s32x_board.py', 'ARES_REVISION'),
    watch=('ares/md/m32x/vdp.cpp', 'ares/md/m32x/pwm.cpp', 'ares/md/m32x/io-internal.cpp', 'ares/md/m32x/io-external.cpp', 'ares/md/m32x/m32x.cpp',
           'mia/medium/mega-32x.cpp'))
MAME_S32X = Upstream(
    'mame-s32x', 'mamedev/mame', 'master', 'Sega 32X adapter: the data port and the frame buffer\'s byte writes our board follows', 'BSD-3-Clause',
    'nothing is compiled: native/s32x_machine/s32x_board.c follows mega32x.cpp on two points', _py('retrorecomp/s32x_board.py', 'MAME_REVISION'),
    watch=('src/mame/shared/mega32x.cpp',))
CHAOTIX_RECOMPILED = Upstream(
    'chaotix-recompiled', 'YuutaTsubasa/ChaotixRecompiled', 'main', 'Sega 32X: what the boot of the adapter leaves', 'MIT',
    'nothing is compiled: retrorecomp/s32x_board.py follows its description of the start', _py('retrorecomp/s32x_board.py', 'CHAOTIX_REVISION'),
    watch=('src/runtime/system.cpp', 'src/runtime/md_bus.cpp'))
GBARECOMP = Upstream(
    'gbarecomp', 'mstan/gbarecomp', 'main', 'Game Boy Advance recompiler and machine runtime', 'PolyForm Noncommercial 1.0.0 plus two MPL-2.0 files',
    'the recompiler and the machine runtime (picture, DMA, timers, sound, saves, real-time clock); the netplay, mod, upscaling and '
    'launcher parts are not used; the two MPL-2.0 files derived from mGBA (the optional high-level BIOS) are compiled with the runtime '
    'and linked into the game, their mode never turned on',
    _py('retrorecomp/gba_conversion.py', 'ENGINE_REV'), checkout='gbarecomp')
ARM_RECOMP_CORE = Upstream(
    'arm-recomp-core', 'mstan/arm-recomp-core', 'master', 'ARM and Thumb decoder, IR, interpreter and C emitter (submodule of gbarecomp)',
    'MIT', 'the decoder, the intermediate form, the reference interpreter and the ARMv4T code emitter, at the revision the engine records',
    Pin('submodule', path='external/arm-recomp-core'), parent=GBARECOMP)
PX68K_LIBRETRO = Upstream(
    'px68k-libretro', 'libretro/px68k-libretro', 'master',
    'X68000 libretro port; private comparison mode only (GPL)', 'GPL-2.0',
    'nothing is compiled or shipped; fixes are rewritten from their description (native/x68000_machine/provenance.json)',
    _py('tools/x68000_reference.py', 'PX68K_REV'),
    also=(Pin('json', 'native/x68000_machine/provenance.json', 'upstream.pinned_checkout'),))
PX68K_HISSORII = Upstream(
    'px68k', 'hissorii/px68k', 'master', 'X68000 machine base (devices, FMGEN OPM), inactive since 2014',
    'Kenjo noncommercial terms (WinX68k lineage), BSD-2-Clause (NONAKA), FMGEN freeware terms',
    'the device sources of x68k/, fmgen/ and the x11 line composition, adapted by tools/x68000_base74.py',
    _py('tools/x68000_reference.py', 'HISSORII_REV'), also=(_py('tools/x68000_base74.py', 'COMMIT'),),
    checkout='px68k-hissorii')
VAMIGA = Upstream(
    'vamiga', 'dirkwhoffmann/vAmiga', 'master',
    'Amiga machine (Agnus, Denise, Paula, CIAs, floppy) with its 68000 core Moira, driven frame by frame by the Amiga export',
    'MPL-2.0 per file (Core); Moira, the CPU inside it, is MIT; the application, not used, is GPL-3.0 or later',
    'Core/ only, copied into a build folder and adapted by retrorecomp/amiga_vamiga.py (each replacement must find its pinned '
    'text exactly once); the application and its tests are not used',
    _py('retrorecomp/amiga_vamiga.py', 'VAMIGA_REV'), checkout='vamiga')
MAME_CDTV = Upstream(
    'mame-cdtv', 'mamedev/mame', 'master', 'Commodore CDTV: the CR-511-B drive and the 6525 port chip our model is rewritten from', 'BSD-3-Clause',
    'nothing is compiled: native/amiga_cdtv/cr511.cpp and tpi6525.h are rewritten from two files; its DMA controller of the CDTV is GPL and was not read',
    _py('retrorecomp/amiga_cd32_build.py', 'MAME_REVISION'),
    watch=('src/devices/machine/cr511b.cpp', 'src/devices/machine/6525tpi.cpp'))
COPPERSCREEN = Upstream(
    'copperscreen', 'ilehtoranta/CopperScreen', 'main', 'Amiga CD32: the Akiko chip and its CD drive our model is rewritten from',
    'MIT; its author names WinUAE (GPL-2.0) as his reference for the chip (licenses/copperscreen.md)',
    'nothing is compiled: native/amiga_cd32/akiko.cpp and the travel times of cd_board.h are rewritten from three of its files',
    _py('retrorecomp/amiga_cd32_build.py', 'COPPERSCREEN_REV'),
    watch=('CopperMod.Amiga.Lightweight/LightweightAkiko.cs', 'CopperMod.Amiga.Lightweight/LightweightAkikoCd.cs',
           'CopperMod.Amiga.Lightweight/LightweightCd32Eeprom.cs'))
HATARI = Upstream(
    'hatari', 'hatari/hatari', 'main',
    'Atari ST machine (WinUAE cycle-exact 68000, Shifter/GLUE/MMU video, YM2149, MFP, IKBD, WD1772 and DMA, IPF/STX/MSA readers) '
    'with its libretro frontend, driven frame by frame by the Atari ST export',
    'GPL-2.0-or-later (three WinUAE headers say version 2 only: a build is GPL-2.0); src/floppies/ipf_dsk.c is BSD-3-Clause',
    'CMakeLists.txt, cmake/ and src/ copied into a build folder and adapted by retrorecomp/atarist_hatari.py (each replacement must '
    'find its pinned text exactly once), built as a static libretro core; no capsimg, zlib, PNG or SDL program',
    _py('retrorecomp/atarist_hatari.py', 'HATARI_REV'), checkout='hatari')
VIRTUALC64 = Upstream(
    'virtualc64', 'dirkwhoffmann/virtualc64', 'master',
    'Commodore 64 machine (VIC-II, the CIAs, the 1541 drive with its own CPU, the CPU Peddle and the sound chip reSID), driven frame by frame by the Commodore 64 export',
    'MPL-2.0 (some files offer GPL-3.0-or-later as a choice); Peddle is MIT, reSID GPL-2.0-or-later, so an exported game is under the GPL',
    'an explicit list of files (native/c64_machine/core/core_files.txt) read from the pinned objects and adapted by retrorecomp/c64_core.py (each edit must find its pinned text exactly once); '
    'no Open ROMs, network, shell, ZIP, JSON or PNG code',
    _py('retrorecomp/c64_core.py', 'REVISION'), checkout='virtualc64')
EMUTOS = Upstream(
    'EmuTOS', 'emutos/emutos', 'master', 'Atari ST operating system booted by a game when the player gives no TOS of his own',
    'GPL-2.0-or-later', 'the official 192 KiB release images and source archive (SourceForge), checked by size and SHA-256; '
    'the UK image and the source archive embedded in a game that boots it',
    _py('retrorecomp/atarist_emutos.py', 'RELEASE_REV'))
MUPEN64PLUS_NEXT = Upstream(
    'mupen64plus-next', 'libretro/mupen64plus-libretro-nx', 'develop',
    'Nintendo 64 machine (Mupen64Plus core with its pure and cached interpreters, the HLE and cxd4 RSP, ParaLLEl-RSP, ParaLLEl-RDP '
    'on Vulkan) with its libretro frontend, driven frame by frame by the Nintendo 64 export',
    'GPL-2.0-or-later core; ParaLLEl-RDP and ParaLLEl-RSP MIT, GNU Lightning LGPL-3.0-or-later, cxd4 CC0-1.0: an export is GPL-3.0; '
    'angrylion (no commercial use) and the GLideN64 renderer (GPL-2.0-only) are never compiled',
    'the parts listed in retrorecomp/n64_core.py (COPIED) copied into a build folder and adapted there (each replacement must find '
    'its pinned text exactly once); eleven unmarked files replaced by our MIT glue (native/n64_machine/glue)',
    _py('retrorecomp/n64_core.py', 'CORE_REV'), checkout='mupen64plus-libretro-nx')
EMIBIOS = Upstream(
    'emibios', 'coolbho3k/emibios', 'main', 'Game Boy Advance BIOS of a game when the player does not choose their own', 'LGPL-3.0-or-later',
    'the BIOS file of the release, unchanged, and its source without a cartridge logo of its test ROM, both in this repository (assets/emibios) and in a '
    'game made with it, whose code is translated like the cartridge\'s, with their notice (licenses/emibios.md)',
    _py('retrorecomp/gba_emibios.py', 'VERSION'), tag='{}')
CBIOS = Upstream(
    'C-BIOS', 'cbios/cbios', 'master', 'MSX BIOS booted by a game when the player gives no MSX BIOS of their own (SourceForge project)',
    'BSD-2-Clause', 'the MSX1, MSX2 and MSX2+ main, logo and sub ROMs and the MSX-MUSIC ROM of the official release archive cbios-0.29a.zip '
    '(SourceForge), checked by size and '
    'SHA-256; embedded in a game that boots them, with their notice (licenses/cbios.md)',
    _py('retrorecomp/msx_cbios.py', 'VERSION'), tag='v{}', home='https://sourceforge.net/projects/cbios/')

EMU2413 = Upstream(
    'emu2413', 'digital-sound-antiques/emu2413', 'develop', 'YM2413 (OPLL) sound chip: MSX-MUSIC on the MSX family', 'MIT',
    'emu2413.c and emu2413.h v1.7.1, vendored unmodified in native/msx_machine/emu2413/ (the commit and the files\' SHA-256 in '
    'revision.json, the same files the NES engine vendors); compiled into an MSX2+ game and an MSX or MSX2 one that plays FM, with its notice (licenses/emu2413.md)',
    Pin('json', 'native/msx_machine/emu2413/revision.json', 'commit'))

ZX_SPECTRUM_ROMS = Upstream(
    'zx-spectrum-roms', 'fuse-emulator/fuse', 'master', 'the Amstrad ZX Spectrum 48K and 128K ROMs a converted snapshot runs on '
    '(the roms folder of the GitHub mirror of the Fuse project)',
    'Amstrad copyright, distribution allowed for emulators without charge for the ROM code (Cliff Lawson, 31 August 1999); '
    'not under the GPL of Fuse (its roms/README.copyright)',
    'roms/48.rom, roms/128-0.rom and roms/128-1.rom only, fetched on first use and checked by size and SHA-256, translated into '
    'every Spectrum game with their notice (licenses/zx-spectrum-roms.md); no Fuse code is used and nothing of it is in this repository',
    _py('retrorecomp/zxs_roms.py', 'SOURCE_COMMIT'),
    watch=('roms/48.rom', 'roms/128-0.rom', 'roms/128-1.rom', 'roms/README.copyright'))

AMSTRAD_CPC_ROMS = Upstream(
    'amstrad-cpc-roms', 'ColinPitrat/caprice32', 'master', 'the Amstrad CPC 6128 system ROM and AMSDOS a converted disk game runs '
    'on (the rom folder of the Caprice32 project)',
    'Amstrad copyright, distribution allowed for emulators without charge for the ROM code (Cliff Lawson, 1999); Locomotive BASIC '
    "not named in it; the ROM files are not Caprice32's code",
    "rom/cpc6128.rom and rom/amsdos.rom only, fetched on first use and checked by size, Git blob SHA-1, MAME's SHA-1 and SHA-256, "
    'translated into every CPC game with their notice (licenses/amstrad-cpc-roms.md); no Caprice32 code is used and nothing of it is '
    'in this repository',
    _py('retrorecomp/cpc_roms.py', 'SOURCE_COMMIT'),
    watch=('rom/cpc6128.rom', 'rom/amsdos.rom'))

# --- shared ------------------------------------------------------------------------------------------------------
SDL = Upstream(
    'SDL', 'libsdl-org/SDL', 'release-2.32.x', 'SDL2 window, audio and input library linked into every export', 'zlib',
    'the SDL2 library built from source and linked into the games (release 2.32.10)',
    _py('retrorecomp/core.py', 'SDL_REV'), checkout='SDL', shared_by=('*',))
LLVM_MINGW = Upstream(
    'llvm-mingw', 'mstorsjo/llvm-mingw', 'master', 'portable Windows C toolchain downloaded by the converter',
    'Apache-2.0 with LLVM exceptions; MinGW-w64 and winpthreads permissive licences',
    'the release archive (clang, libc++, MinGW-w64 runtime), checked by SHA-256',
    _py('retrorecomp/toolchain.py', 'LLVM_MINGW_VERSION'), tag='{}', shared_by=('*',))
ANDROID_NDK = Upstream(
    'android-ndk', 'prebuilts/ndk', 'main', "Android's C and C++ libraries for the games of the Android app",
    'BSD, MIT, ISC, Apache-2.0; Apache-2.0 with LLVM exceptions; kernel headers GPL-2.0 WITH Linux-syscall-note',
    'headers, start files and libraries for 64-bit ARM, packed out of the public repositories at this tag',
    _py('retrorecomp/android_kit.py', 'NDK_VERSION'), tag='ndk-r{}', shared_by=('sms', 'gg', 'sg1000', 'coleco', 'zxs', 'cpc', 'msx', 'msx2', 'gb', 'gbc', 'nes', 'pce', 'gnw'),
    home='https://android.googlesource.com/platform/prebuilts/ndk')
CMAKE = Upstream(
    'CMake', 'Kitware/CMake', 'master', 'build generator downloaded with the portable toolchain', 'BSD-3-Clause',
    'the Windows release archive, checked by SHA-256',
    _py('retrorecomp/toolchain.py', 'CMAKE_VERSION'), tag='v{}', shared_by=('*',))
NINJA = Upstream(
    'Ninja', 'ninja-build/ninja', 'master', 'build tool downloaded with the portable toolchain', 'Apache-2.0',
    'the Windows release archive, checked by SHA-256',
    _py('retrorecomp/toolchain.py', 'NINJA_VERSION'), tag='v{}', shared_by=('*',))
CCACHE = Upstream(
    'ccache', 'ccache/ccache', 'master', 'compiler cache of the compiled-code cache (object_store), downloaded by the converter',
    'GPL-3.0-or-later (a separate program the converter runs; nothing of it is linked into a game)',
    'the Windows release archive, checked by size and SHA-256 (its minisign signature checked when pinned)',
    _py('retrorecomp/object_store.py', 'CCACHE_VERSION'), tag='v{}', shared_by=('*',))
UPX = Upstream(
    'UPX', 'upx/upx', 'devel', 'executable packer for the finished games', 'GPL with special exception for packed executables',
    'the official 5.3.1 binaries (Windows and Linux) and the corresponding source archive in licenses/',
    _py('retrorecomp/packing.py', 'UPX_VERSION'), tag='v{}', shared_by=('*',))
SST_Z80 = Upstream(
    'SingleStepTests/z80', 'SingleStepTests/z80', 'main', 'independent Z80 test vectors (development tests only)', 'MIT',
    'fetched on demand by tools/fetch_z80_vectors.py into .deps; not shipped',
    _py('tools/fetch_z80_vectors.py', 'REVISION'), shared_by=('sms', 'gg', 'md', 'msx', 'msx2', 'msx2plus', 'sg1000', 'coleco'))
SST_SM83 = Upstream(
    'SingleStepTests/sm83', 'SingleStepTests/sm83', 'main', 'independent SM83 test vectors (development tests only)', 'MIT',
    'fetched on demand by tools/fetch_sm83_vectors.py into .deps, checked against a pinned digest; not shipped',
    _py('tools/fetch_sm83_vectors.py', 'REVISION'), shared_by=('gb', 'gbc'))
SST_HUC6280 = Upstream(
    'SingleStepTests/huc6280', 'SingleStepTests/huc6280', 'main', 'independent HuC6280 test vectors (development tests only)', 'MIT',
    'fetched on demand by tools/fetch_huc6280_vectors.py into .deps, checked against a pinned digest; not shipped',
    _py('tools/fetch_huc6280_vectors.py', 'REVISION'), shared_by=('pce',))
SST_M68000 = Upstream(
    'SingleStepTests/m68000', 'SingleStepTests/m68000', 'main', 'independent 68000 test vectors (development tests only)',
    'MIT', 'a small extract stored in tests/fixtures (md-prefetch, md-exceptions); not shipped',
    Pin('json', 'tests/fixtures/md-prefetch/cases.json', 'revision'),
    also=(Pin('json', 'tests/fixtures/md-exceptions/cases.json', 'revision'),), shared_by=('md',))

SST_65816 = Upstream(
    'SingleStepTests/65816', 'SingleStepTests/65816', 'main', 'independent 65816 test vectors (development tests only)', 'MIT',
    'fetched on demand by tools/fetch_snes_vectors.py into .deps (an evenly spaced sample of each family, the whole corpus '
    'checked against a pinned digest); not shipped',
    _py('tools/fetch_snes_vectors.py', 'REVISION_65816'), shared_by=('snes',))
SST_SPC700 = Upstream(
    'SingleStepTests/spc700', 'SingleStepTests/spc700', 'main', 'independent SPC700 test vectors (development tests only)', 'MIT',
    'fetched on demand by tools/fetch_snes_vectors.py into .deps (an evenly spaced sample of each family, the whole corpus '
    'checked against a pinned digest); not shipped',
    _py('tools/fetch_snes_vectors.py', 'REVISION_SPC700'), shared_by=('snes',))

SCUMMVM = Upstream(
    'ScummVM', 'scummvm/scummvm', 'master', 'runtime of the adventure exes (a separate GPL program, patched by native/scummvm)',
    'GPL-3.0-or-later (third-party parts of ScummVM keep the notices of its LICENSES/ folder)',
    'the release tree at the pin with the patch series of native/scummvm, built per engine family by scummvm_build; '
    'fetched into .deps at build time, never copied into the repository; corresponding source by tools/build_scummvm_source_archive.py',
    _py('retrorecomp/scummvm_build.py', 'SCUMMVM_REV'), checkout='scummvm')
GW_LIBRETRO = Upstream(
    'gw-libretro', 'libretro/gw-libretro', 'master', 'script engine of the LCD handhelds (Game & Watch): gwlua, retroluxury and bzip2 1.0.6 inside it',
    'zlib (gwlua/lua/class.lua MIT, bzip2 its own BSD-like licence, the font CC0)',
    'its script library, timers, sounds and bzip2, copied from the pinned checkout into each project with the marked edits of gamewatch_build.EDITS; '
    'one start script of its games/ folder per game listed in gamewatch_start; not its file reader, drawing, libretro layer or Lua 5.3.0',
    _py('retrorecomp/gamewatch_build.py', 'ENGINE_REV'), checkout='gw-libretro')
LUA = Upstream(
    'Lua', 'lua/lua', 'master', 'the language of the LCD handhelds (Game & Watch): its last 5.3, in the place of the 5.3.0 gw-libretro carries', 'MIT',
    'the interpreter and its libraries, unchanged, copied from the pinned checkout into each project; neither lua.c nor its tests',
    _py('retrorecomp/gamewatch_build.py', 'LUA_REV'), checkout='lua')
FREETYPE = Upstream(
    'FreeType', 'freetype/freetype', 'master', 'font renderer of the ScummVM runtime (its GUI themes need it)',
    'FreeType License (FTL)', 'the library, static, without zlib, png, bzip2, HarfBuzz or Brotli, linked into the ScummVM runtime',
    _py('retrorecomp/scummvm_build.py', 'FREETYPE_REV'), checkout='freetype')
LIBOGG = Upstream(
    'libogg', 'xiph/ogg', 'master', 'Ogg container library under the Ogg Vorbis decoder of the ScummVM runtime', 'BSD-3-Clause',
    'the library, static, built by scummvm_build into the decoders\' prefix and linked into the runtime (licenses/audio-decoders.md)',
    _py('retrorecomp/scummvm_build.py', 'OGG_REV'), checkout='ogg')
LIBVORBIS = Upstream(
    'libvorbis', 'xiph/vorbis', 'master', 'Ogg Vorbis decoder of the ScummVM runtime (CD tracks ripped to files, compressed speech)',
    'BSD-3-Clause', 'libvorbis and libvorbisfile, static, linked into the runtime (licenses/audio-decoders.md)',
    _py('retrorecomp/scummvm_build.py', 'VORBIS_REV'), checkout='vorbis')
LIBFLAC = Upstream(
    'flac', 'xiph/flac', 'master', 'FLAC decoder of the ScummVM runtime', 'BSD-3-Clause (the library; the flac programs are not built)',
    'libFLAC only, static: no programs, no C++ library, no Ogg container (licenses/audio-decoders.md)',
    _py('retrorecomp/scummvm_build.py', 'FLAC_REV'), checkout='flac')
LIBMAD = Upstream(
    'libmad', 'mad/libmad', 'master', 'MP3 decoder of the ScummVM runtime (SourceForge project; no git repository)',
    'GPL-2.0-or-later (fine in the GPL-3.0-or-later runtime; never linked into MIT code)',
    'the release tarball libmad-0.15.1b.tar.gz (502,379 bytes), checked by size and SHA-256, compiled by scummvm_build with its own '
    'configuration (autotools are not run), with Debian\'s two security patches of 0.15.1b-8+deb9u1 carried in native/scummvm/libmad, '
    'static, linked into the runtime (licenses/audio-decoders.md)',
    _py('retrorecomp/scummvm_build.py', 'LIBMAD_VERSION'), tag='{}',
    home='https://sourceforge.net/projects/mad/')

COMMON: tuple[Upstream, ...] = (SDL, LLVM_MINGW, ANDROID_NDK, CMAKE, NINJA, CCACHE, UPX, SST_Z80, SST_SM83, SST_HUC6280, SST_M68000, SST_65816, SST_SPC700)

# --- the machines ------------------------------------------------------------------------------------------------
# A new machine adds its key here, in the same change as its profile (tests/test_upstreams.py fails otherwise),
# and a row to each table of docs/UPSTREAMS.md.
MACHINE_UPSTREAMS: dict[str, tuple[Upstream, ...]] = {
    'sms': (SMSGGRECOMP, Z80_RECOMP_CORE),
    'gg': (SMSGGRECOMP, Z80_RECOMP_CORE),
    'gb': (GB_RECOMPILED,),
    'gbc': (GB_RECOMPILED,),
    'nes': (NESRECOMP,),
    'md': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, Z80_RECOMP_CORE, RBENGINE),
    'snes': (SNESRECOMP,),
    'ng': (GEOLITH, LITHOGEN, SEGAGENESISRECOMP, M68K_RECOMP_CORE),
    'cps1': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    'cps2': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    # The Konami 68000 boards: the parts of the Capcom boards; MAME's Konami drivers and chips are the model.
    'konami': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    # Konami's GX400 family: the same.
    'gx400': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    # Mitchell's Kabuki board: one Z80 (Geolith's core), ymfm's YM2413; MAME's driver is the model.
    'mitchell': (GEOLITH, YMFM, MAME),
    # The Sega System 16 and System 18: the CPS-1's route.
    'sys16': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    'sys18': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    # The Mega-CD: its own pins, beside the Mega Drive's and never in place of them.
    'megacd': (SEGACDRECOMP, SEGACD_GENESIS, SEGACD_M68K, GEOLITH, LIBCHDR),       # of Geolith, its Z80 core only (z80_boards); of libchdr, two decoders it bundles (disc_pack)
    'x68': (PX68K_HISSORII, PX68K_LIBRETRO, SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH),
    'gba': (GBARECOMP, ARM_RECOMP_CORE, EMIBIOS),
    'pce': (PCENGINERECOMP,),
    # The PC Engine CD is the PC Engine's machine with a disc: the same engine, and libchdr for the CHD.
    'pcecd': (PCENGINERECOMP, LIBCHDR),
    'cdi': (CDIPC, M68K_CORE_CDI, LIBCHDR),          # of libchdr, two decoders it bundles (disc_pack.stage_decoder)
    'saturn': (SATURN_ENGINE, LIBCHDR),              # of libchdr, two decoders it bundles (disc_pack.stage_decoder)
    'c64': (VIRTUALC64,),
    # Everything the Amiga's native code comes from is vAmiga's Moira: its handlers, and the instructions' lengths through its disassembler.
    'amiga': (VAMIGA,),
    'a1200': (VAMIGA,),          # the same vAmiga and Moira, run with the A1200 model
    'cd32': (VAMIGA, COPPERSCREEN, LIBCHDR),           # the Amiga CD32: the A1200 model, with the drive and Akiko of native/amiga_cd32; of libchdr, two decoders it bundles
    'cdtv': (VAMIGA, MAME_CDTV, COPPERSCREEN, LIBCHDR),           # the Commodore CDTV: the Amiga 500 model, with the board of native/amiga_cdtv (its head takes the CD32's times)
    # The Atari ST runs on Hatari; the decoder of m68k-recomp-core will structure its guarded native steps (the bodies are Hatari's
    # own handlers), under Matthew Stan's permission of 6 November 2026 to combine it with GPL code in Retro-Recomp's exports.
    'atarist': (HATARI, EMUTOS, SEGAGENESISRECOMP, M68K_RECOMP_CORE),
    # The Nintendo 64 runs on Mupen64Plus-Next; its native blocks call the core's own instruction functions.
    'n64': (MUPEN64PLUS_NEXT,),
    'gnw': (GW_LIBRETRO, LUA),
    'scummvm': (SCUMMVM, FREETYPE, LIBOGG, LIBVORBIS, LIBFLAC, LIBMAD),
    'psx': (BEETLE_PSX, VULKAN_HEADERS, PSXRECOMP),
    # The MSX runs on the banked Z80 chain of the Master System (smsggrecomp's generator on the MSX's own region map) and boots C-BIOS.
    'msx': (SMSGGRECOMP, Z80_RECOMP_CORE, CBIOS, EMU2413),
    'msx2': (SMSGGRECOMP, Z80_RECOMP_CORE, CBIOS, EMU2413),
    'msx2plus': (SMSGGRECOMP, Z80_RECOMP_CORE, CBIOS, EMU2413),
    # The ZX Spectrum on the same chain, on its own machine description, with the Amstrad ROMs.
    'zxs': (SMSGGRECOMP, Z80_RECOMP_CORE, ZX_SPECTRUM_ROMS),
    # The SG-1000 runs on the same banked Z80 chain on its own region map; it boots by itself (no BIOS, so no C-BIOS).
    'sg1000': (SMSGGRECOMP, Z80_RECOMP_CORE),
    # The ColecoVision on the same chain, on its own region map; the BIOS is the player's own (no pinned ROM source, so no entry for it).
    'coleco': (SMSGGRECOMP, Z80_RECOMP_CORE),
    # The Amstrad CPC: the same banked Z80 chain, the route of its games; its chips are our own C, written from
    # floooh/chips (zlib) and Clock Signal (MIT) read as documentation, nothing of them compiled.
    'cpc': (SMSGGRECOMP, Z80_RECOMP_CORE, AMSTRAD_CPC_ROMS),
    # The Sega System 32: MAME's driver gives the board data, MAME's V60 core is the reference to stage; nothing is compiled yet.
    'sys32': (MAME_SYS32, GEOLITH, YMFM),
    's32x': (SH2_CORE, ARES_S32X, MAME_S32X, CHAOTIX_RECOMPILED),
    # The Sega X Board: the 68000 chain, the YM2151, the catalogue and the board model from MAME's driver.
    'xboard': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    # The Sega Y Board: the same.
    'yboard': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
    # The Sega System 24: the 68000 chain and the catalogue.
    'sys24': (SEGAGENESISRECOMP, M68K_RECOMP_CORE, GEOLITH, YMFM, MAME),
}
# A machine with no upstream of its own says why (an empty tuple above is refused without a reason here).
NO_UPSTREAM: dict[str, str] = {}


def all_upstreams() -> list[Upstream]:
    """Every upstream once, in declaration order (machines first, then the shared ones)."""
    seen: dict[str, Upstream] = {}
    for items in MACHINE_UPSTREAMS.values():
        for item in items:
            seen.setdefault(item.key, item)
    for item in COMMON:
        seen.setdefault(item.key, item)
    return list(seen.values())


def consoles_of(upstream: Upstream) -> tuple[str, ...]:
    """The machine ids that use this upstream, in registry order ('*' entries mean all of them)."""
    if '*' in upstream.shared_by:
        return tuple(MACHINE_UPSTREAMS)
    ids = [machine for machine, items in MACHINE_UPSTREAMS.items() if upstream in items]
    ids += [machine for machine in upstream.shared_by if machine not in ids]
    return tuple(ids)


# --- reading a pin -----------------------------------------------------------------------------------------------
def _constant(tree: ast.AST, name: str):
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    return None


def read_pin(pin: Pin, root: Path = ROOT) -> str | None:
    """The revision or version the code holds, or None when it cannot be read. Submodules are not handled here."""
    try:
        path = root / pin.file
        if pin.kind == 'python':
            value = _constant(ast.parse(path.read_text(encoding='utf-8')), pin.name)
        elif pin.kind == 'dict':
            value = _constant(ast.parse(path.read_text(encoding='utf-8')), pin.name)[pin.key][pin.index]
        elif pin.kind == 'json':
            value = json.loads(path.read_text(encoding='utf-8'))
            for part in pin.name.split('.'):
                value = value[part]
        else:
            return None
    except (OSError, ValueError, KeyError, IndexError, TypeError, SyntaxError):
        return None
    return value if isinstance(value, str) and value else None


def pin_of(upstream: Upstream, root: Path = ROOT, *, allow_git: bool = True) -> str | None:
    """The upstream's pin; a submodule is read from the pinned checkout under .deps when it is there."""
    if upstream.pin.kind != 'submodule':
        return read_pin(upstream.pin, root)
    parent = upstream.parent
    revision = read_pin(parent.pin, root) if parent is not None else None
    checkout = root / '.deps' / parent.checkout if parent is not None else None
    if not (allow_git and revision and checkout and (checkout / '.git').exists()):
        return None
    try:
        done = subprocess.run(['git', '-C', str(checkout), 'ls-tree', revision, upstream.pin.path],
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30, check=True,
                              creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
    except (OSError, subprocess.SubprocessError):
        return None
    fields = done.stdout.split()
    return fields[2] if len(fields) >= 3 and fields[0] == '160000' else None


def release_tag(upstream: Upstream, version: str) -> str:
    return upstream.tag.format(version)
