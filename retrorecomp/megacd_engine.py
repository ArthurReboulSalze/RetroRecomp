"""The Mega-CD's engine: mstan's segacdrecomp at a fixed revision (docs/MEGACD.md, docs/UPSTREAMS.md).

The engine is fetched with the submodules it needs (the Genesis engine it pins, the 68000 core with contexts, the Z80 ABI, the disc table types) into a
checkout of its own, `.deps/segacdrecomp`, apart from the Mega Drive's `.deps/segagenesisrecomp`: the two revisions of the Genesis engine live side by
side and the Mega Drive's is never touched. Our changes are anchored edits of a staged copy (megacd_patches.py), never a fork and never an edit of the
checkout. The pins are changed only on a review (mstan's engine is being refactored): nothing follows it by itself.

A conversion copies what the build reads into its own project folder (`stage`), file by file with `write_if_changed`: a second pass recompiles nothing.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Callable

from .conversion_common import replace_counted, write_if_changed
from .core import ASSETS, ROOT, ConversionError, run, serialized_setup
from .gun16_runtime import md_bus
from .megacd_patches import BUS, CLOCKS, PATCHES, WORDS
from .pinned_text import ARITHMETIC_CLOCKS, cut

SEGACD_REPO = 'mstan/segacdrecomp'
SEGACD_REV = '73c9508cf2fa21a5c7f7c9270bdc65bcb329d7c8'
# The commits its submodules stand at: a checkout that differs is refused, whatever a later `git submodule update` does.
GENESIS_REV = '767e17df75a7276c24ccae62229153bfd52c9cca'
M68K_REV = '6326f4f70d9f3b144fa9d39786da61f87c3ed172'
Z80_REV = '7a33d54bcc077d1d6f35b5dae4a2531457beedd8'
IMAGE_REV = '43ffef557478a3acc402c2f8a9cc76dbda03dbcd'
GENESIS = 'external/segagenesisrecomp'
M68K = f'{GENESIS}/external/m68k-recomp-core'
# (path below the checkout, repository that holds it, its path there, revision), in the order they are fetched.
SUBMODULES = (
    (GENESIS, '.', GENESIS, GENESIS_REV),
    ('external/recomp-image-core', '.', 'external/recomp-image-core', IMAGE_REV),
    (M68K, GENESIS, 'external/m68k-recomp-core', M68K_REV),
    (f'{GENESIS}/external/z80-recomp-core', GENESIS, 'external/z80-recomp-core', Z80_REV),
)

# What a build reads, as patterns below the checkout. The standalone runner, the disc archive, the audio mixer and the BIOS services are not taken.
COMPILED = tuple(f'runner/cd/{name}.c' for name in (
    'machine', 'segacd', 'segacd_coordinator', 'z80_native', 'rf5c164', 'cdd', 'cdc', 'sector', 'stamp', 'dma', 'fader', 'cdda', 'm68k_floor')) + (
    f'{GENESIS}/runner/video/genesis_bus.c', f'{GENESIS}/runner/video/genesis_vdp.c', 
    f'{GENESIS}/recompiler/src/rom_parser.c', f'{M68K}/runtime/m68k_step.c', f'{M68K}/common/m68k_decoder.c', f'{M68K}/common/m68k_validator.c',
    f'{M68K}/common/m68k_timing.c')
# The YM2612 of a game's sound (megacd_sound.cpp): ymfm (BSD-3-Clause), as the Genesis engine carries it.
YMFM = f'{GENESIS}/runner/external/ymfm/src'
SOUND = (f'{YMFM}/ymfm_opn.cpp', f'{YMFM}/ymfm_adpcm.cpp', f'{YMFM}/ymfm_ssg.cpp')
READ = (f'{YMFM}/*.h', f'{YMFM}/*.ipp', 'runner/cd/*.h', 'runner/cd/*.inc', f'{GENESIS}/runner/*.h', f'{GENESIS}/runner/audio/event_queue.h', f'{GENESIS}/runner/video/*.h', 
        f'{GENESIS}/recompiler/src/rom_parser.h', f'{M68K}/runtime/*.h', f'{M68K}/common/*.h', f'{GENESIS}/external/z80-recomp-core/include/**/*.h',
        'external/recomp-image-core/include/**/*.h')
INCLUDES = ('runner/cd', f'{GENESIS}/runner', f'{GENESIS}/runner/video', f'{GENESIS}/recompiler/src', f'{M68K}/runtime',
            f'{M68K}/common', f'{GENESIS}/external/z80-recomp-core/include', 'external/recomp-image-core/include')

# The part of native/md_exception_decode.h `instruction_words` takes.
INSTRUCTION_WORDS = ('/* The effective addresses by the six-bit EA field', '/* 1 when the opcode word is not an instruction')


def checkout_path() -> Path:
    return ROOT / '.deps' / 'segacdrecomp'


@serialized_setup
def checkout(emit: Callable[[str], None] = print) -> Path:
    """The engine at its pinned revision, cloned on first use. An edited checkout is refused, never reset."""
    engine = checkout_path()

    def git(*arguments, timeout=900, at='.'):
        return run(['git', '-C', engine / at, *arguments], timeout=timeout)
    if not (engine / '.git').exists():
        emit('Downloading the pinned Mega-CD engine (PolyForm Noncommercial)…')
        engine.parent.mkdir(parents=True, exist_ok=True)
        run(['git', 'clone', '--no-checkout', f'https://github.com/{SEGACD_REPO}.git', engine], timeout=1800)
    populated = (engine / 'runner/cd/machine.c').is_file()
    if populated and git('status', '--porcelain', '--untracked-files=no', '--ignore-submodules=untracked').strip():
        raise ConversionError('The cached Mega-CD engine has local changes; refusing to use or replace them.')
    if git('rev-parse', 'HEAD').strip() != SEGACD_REV or not populated:
        emit('Checking out the pinned Mega-CD engine revision…')
        git('fetch', 'origin', SEGACD_REV)
        git('checkout', '--detach', SEGACD_REV)
    if git('rev-parse', 'HEAD').strip() != SEGACD_REV:
        raise ConversionError('Unexpected Mega-CD engine revision.')
    for path, owner, below, revision in SUBMODULES:
        recorded = git('ls-tree', 'HEAD', below, at=owner).split()
        if len(recorded) < 3 or recorded[0] != '160000' or recorded[2] != revision:
            raise ConversionError(f'The Mega-CD engine records another revision of {below} than the one pinned here.')
        if not any(item.name != '.git' for item in (engine / path).glob('*')):
            git('submodule', 'update', '--init', below, at=owner)
        if git('rev-parse', 'HEAD', at=path, timeout=60).strip() != revision:
            raise ConversionError(f'The {below} submodule of the Mega-CD engine is not at its pinned revision.')
    return engine


def staged_files(engine: Path) -> list[str]:
    """The files of the engine a build reads, as paths below it."""
    found = {path.relative_to(engine).as_posix() for pattern in READ for path in engine.glob(pattern)}
    missing = [name for name in (*COMPILED, *SOUND) if not (engine / name).is_file()]
    if missing or not found:
        raise ConversionError(f'The Mega-CD engine lacks {", ".join(missing) or "its headers"}.')
    return sorted(found | set(COMPILED) | set(SOUND))


def patched(name: str, text: str, patches=PATCHES) -> str:
    """The text of one engine file with our patches. Every anchor must occur exactly as often as the patch says."""
    for file, old, new, count, _reason in patches:
        if file == name:
            text = replace_counted(text, old, new, count=count, error=lambda lost, name=name: ConversionError(
                f'The pinned Mega-CD engine moved: {name} no longer holds {lost.strip()[:80]!r} as expected.'))
    return text


def arithmetic_clocks() -> str:
    """The clocks of MULU, MULS, DIVU and DIVS from their operands: the text every 68000 of the project takes from `native/md_prefetch.inc`."""
    text = (ASSETS / 'native/md_prefetch.inc').read_text(encoding='utf-8')
    return cut(text, *ARITHMETIC_CLOCKS).replace('unsigned rr_md_', 'static unsigned rr_')


def instruction_words() -> str:
    """`rr_md_mc68000_word` and the addressing modes it reads: the text every 68000 of the project takes from `native/md_exception_decode.h`."""
    text = (ASSETS / 'native/md_exception_decode.h').read_text(encoding='utf-8')
    return cut(text, *INSTRUCTION_WORDS)


def stage(engine: Path, target: Path) -> Path:
    """Write the patched copy of what a build reads to `target` (LF whatever the checkout's line ends; unchanged files keep their time)."""
    engine, target = Path(engine), Path(target)
    names = staged_files(engine)
    wanted = defaultdict(int)
    for file, *_rest in PATCHES:
        wanted[file] += 1
    absent = sorted(set(wanted) - set(names))
    if absent:
        raise ConversionError(f'The Mega-CD engine lacks {", ".join(absent)}.')
    for name in names:
        data = (engine / name).read_bytes().replace(b'\r\n', b'\n')
        if name in wanted:
            text = patched(name, data.decode('utf-8')).replace(CLOCKS, CLOCKS + arithmetic_clocks()).replace(WORDS, WORDS + instruction_words())
            data = (md_bus(text) if name == BUS else text).encode('utf-8')          # port 2 as a light gun: the Mega Drive's own edits
        write_if_changed(target / name, data)
    return target
