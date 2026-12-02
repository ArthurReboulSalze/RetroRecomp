"""The MAME sources the System 32 machine compiles: MAME's V60 core (BSD-3-Clause), fetched file by file at a pinned revision, checked
by size and SHA-256, and staged with our anchored edits (licenses/sys32-mame.md).

The staged core is the reference of every conversion and the counted fallback of a game. « MAME wins » is the rule of its semantics:
the edits change what C leaves undefined (fixed to what MAME's x86-64 build gives) and what would crash the program, and open the class
to its C interface (native/sys32_machine/sys32_v60.cpp); none changes a defined result. An edit whose text moved refuses the source.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from . import sys32_catalogue
from .conversion_common import replace_counted, write_if_changed

MAME_REVISION = sys32_catalogue.MAME_REVISION
SOURCE_URL = f'https://raw.githubusercontent.com/mamedev/mame/{MAME_REVISION}/'
V60 = 'src/devices/cpu/v60/'
# path in MAME -> (bytes, SHA-256)
FILES = {
    'src/devices/cpu/v60/v60.cpp': (19366, '9139c91721deea4dc1a366c908e12cf699093f5bb0647e7812e94faf0d612ec6'),
    'src/devices/cpu/v60/v60.h': (22588, '7cf4f5e1908e8a7a0881762a806af7d9471b87bbce5b08d4e662ca37c3f41f1c'),
    'src/devices/cpu/v60/am.hxx': (1392, '9d8487a6580c918209408d1f406bd9053e842cb722520f7f135934cc174baa69'),
    'src/devices/cpu/v60/am1.hxx': (35435, '15c87b1f85a1a35165889f16b806a28945bf46daea2762384768339040f480c7'),
    'src/devices/cpu/v60/am2.hxx': (27391, 'f488fdfabee9202f016523031a72edbc5404773355a7c37b35cffd271c3f8043'),
    'src/devices/cpu/v60/am3.hxx': (23719, 'ddd3e3cec7ad4475a667c6eb404dc9191af6951fdaa5db199df2839bab2439da'),
    'src/devices/cpu/v60/op12.hxx': (43736, 'fe84cb2d59fde741d800621032b783a81235cf306e62f42b4eebbac30f62f459'),
    'src/devices/cpu/v60/op2.hxx': (7205, 'e5c5924526c2bc776c35b27d84008ed73cda0c52aab52f9130303099b4ec5e12'),
    'src/devices/cpu/v60/op3.hxx': (12570, 'beaaf4b62b79f819cac577c23c6f6e2731b4483e7f3a2d0ed4961a29b64540cb'),
    'src/devices/cpu/v60/op4.hxx': (4241, '44d61a79413b81adfa752529c9e8ceace78b84cb5df854ba3e1e738a9513e2d7'),
    'src/devices/cpu/v60/op5.hxx': (1570, 'f890d81a10e12428e1607877171b6c2b28a9aff5346b17945c5326735398d32c'),
    'src/devices/cpu/v60/op6.hxx': (3652, '681b7f3708ddf98030852519faf7bd560f736913b8cb6c28eec1bcb484eb4eff'),
    'src/devices/cpu/v60/op7a.hxx': (25384, '04bb70601d69015cb6fbb6e577d22392da5221ac7620479c5cb85fc0eb1921f8'),
    'src/devices/cpu/v60/optable.hxx': (9008, '6a963502a50d9795adb9dd0c8c71aed69adbba46b5cf13ffd573ae4c16812bbd'),
}

# file -> ((text, its replacement, how many times it occurs), ...)
EDITS = {
    'v60.h': (
        ('private:\n', 'public:\n', 1),
        ('protected:\n', 'public:\n', 1),
        # The registers and the flags live where the native steps reach them too (sys32_v60.h): one copy for both paths.
        ('\tuint32_t              m_reg[68];\n\tstruct {\n\t\tuint8_t CY;\n\t\tuint8_t OV;\n\t\tuint8_t S;\n\t\tuint8_t Z;\n\t}                   m_flags;\n',
         '\tuint32_t              (&m_reg)[68] = sys32_v60_live.reg;\n\tSys32V60Flags         &m_flags = sys32_v60_live.flags;\n', 1),
    ),
    'v60.cpp': (
        ('#include "v60d.h"\n', '', 1),
        ('return std::make_unique<v60_disassembler>();', 'return nullptr;', 1),
    ),
    'am2.hxx': (
        # The eighth mode as an address operand: the core logs it (« f1lap trips this, why? ») and goes on with what the operand before it
        # left. A left-over address taken as a register number would leave the register file: that stops, the rest stays as in MAME.
        ('\tlogerror("CPU - AM2 - 1 (PC=%06x)", PC);\n',
         '\tif (m_amflag && m_amout > 31)\n\t\tfatalerror("CPU - AM2 - 1 (PC=%06x)\\n", PC);\n', 1),
    ),
    'op12.hxx': (
        # A bit number or a shift count at or above the width: x86's shifts take it modulo 32.
        ('(1 << m_op1)', 'int(x86_shl(1, m_op1))', 8),
        ('tmp = ((1 << (count)) - 1);', 'tmp = x86_shl(1, (count)) - 1;', 1),
        ('\ttmp <<= (bitsize - (count)); \\\n\tif', '\ttmp = x86_shl(tmp, (bitsize - (count))); \\\n\tif', 1),
        ('_CY = (uint8_t)(((val) >> (bitsize - count)) & 1);', '_CY = (uint8_t)(x86_shr((val), (bitsize - count)) & 1);', 1),
        ('_CY = (uint8_t)(((val) >> (count - 1)) & 1);', '_CY = (uint8_t)(x86_shr((val), (count - 1)) & 1);', 1),
        ('appb = ((int8_t)appb) >> count;', 'appb = x86_sar((int8_t)appb, count);', 1),
        ('apph = ((int16_t)apph) >> count;', 'apph = x86_sar((int16_t)apph, count);', 1),
        ('appw = ((int32_t)appw) >> count;', 'appw = x86_sar((int32_t)appw, count);', 1),
        ('appb <<= count;', 'appb = x86_shl(appb, count);', 2),
        ('apph <<= count;', 'apph = x86_shl(apph, count);', 2),
        ('appw <<= count;', 'appw = x86_shl(appw, count);', 2),
        ('appb >>= -count;', 'appb = x86_shr(appb, -count);', 1),
        ('apph >>= -count;', 'apph = x86_shr(apph, -count);', 1),
        ('appw >>= -count;', 'appw = x86_shr(appw, -count);', 1),
        # Divisions a PC's processor refuses: MAME's program stops there with the host's exception (seen on the 0.289 binary), so it gives no
        # result to follow. A quotient that does not fit, or a division by zero, keeps the destination and sets OV: the NEC manual, here the
        # only source. The remainder of the most negative number by -1 is 0.
        ('appw = (int32_t)appw % (int32_t)m_op1;', 'appw = m_op1 == 0xffffffff ? 0 : (int32_t)appw % (int32_t)m_op1;', 1),
        ('\ta = div_64x32_rem(dv, m_op1, b);\n',
         '\tif (!x86_div_64x32(dv, int32_t(m_op1), a, b))\n\t{\n\t\t_OV = 1;\n\t\tF12END();\n\t}\n', 1),
        ('\ta = divu_64x32_rem(dv, m_op1, b);\n',
         '\tif (!x86_divu_64x32(dv, m_op1, a, b))\n\t{\n\t\t_OV = 1;\n\t\tF12END();\n\t}\n', 1),
    ),
    'op7a.hxx': (
        ('x = ((1 << (x)) - 1)', 'x = (x86_shl(1, (x)) - 1)', 2),
        ('m_modwritevalw <<= 32 - appw;', 'm_modwritevalw = x86_shl(m_modwritevalw, 32 - appw);', 1),
        ('m_op1 >>= (32 - m_lenop1);', 'm_op1 = x86_shr(m_op1, 32 - m_lenop1);', 1),
    ),
    'op2.hxx': (
        ('(uint32_t)(int64_t)val;', '(uint32_t)x86_float_to_int64(val);', 1),
        ('appf /= 1 << -(int16_t)m_op1;', 'appf /= (float)(int32_t)x86_shl(1, -(int16_t)m_op1);', 1),
        ('appf *= 1 << m_op1;', 'appf *= (float)(int32_t)x86_shl(1, m_op1);', 1),
    ),
}


def directory() -> Path:
    from .paths import ROOT
    return ROOT / '.deps' / f'mame-sys32-{MAME_REVISION[:12]}'


def _good(path: Path, size: int, digest: str) -> bool:
    try:
        return path.stat().st_size == size and hashlib.sha256(path.read_bytes()).hexdigest() == digest
    except OSError:
        return False


def fetch(emit=print) -> Path:
    """The folder holding the pinned files under their MAME paths, fetched and checked on first use (conversions wait on one lock)."""
    from .library import entry_lock
    folder = directory()
    with entry_lock(folder, timeout=900):
        missing = [name for name, (size, digest) in FILES.items() if not _good(folder / name, size, digest)]
        if missing:
            from .updater import download_pinned
            emit('Sega System 32: fetching the V60 core of MAME (BSD-3-Clause) at its pinned revision.')
            for name in missing:
                size, digest = FILES[name]
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                partial = target.with_name(target.name + '.partial')
                partial.unlink(missing_ok=True)
                download_pinned(SOURCE_URL + name, partial, size, digest, size, f'{name}: not the pinned MAME source.')
                partial.replace(target)
    return folder


def adapted(name: str, text: str) -> str:
    """One staged file of the V60 core with its anchored edits."""
    for old, new, count in EDITS.get(name, ()):
        text = replace_counted(text, old, new, count=count, error=lambda old: ValueError(
            f'The V60 core of the pinned MAME changed ({name}): {old[:80]!r}'))
    return text


def stage(target: Path, emit=print) -> list[Path]:
    """Writes the adapted V60 core below `target` and returns its files; unchanged files are not rewritten."""
    folder, staged = fetch(emit), []
    target.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if name.startswith(V60):
            short = name.removeprefix(V60)
            write_if_changed(target / short, adapted(short, (folder / name).read_text(encoding='utf-8')).encode())
            staged.append(target / short)
    return staged
