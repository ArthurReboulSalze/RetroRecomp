"""The Amiga CD32's changes to the adapted vAmiga Core (MIT script; the files it changes stay MPL-2.0).

vAmiga has the CD32's processor, chips, memory and extended ROM, but no Akiko. This layer gives the Core one small port
(`RrAkikoBus`, Components/Memory/Memory.h) through which native/amiga_cd32 plugs its own Akiko in: the accesses of the CPU to $B80000,
one call per line, the level 2 interrupt held while Akiko asks for it, and the CPU's RESET instruction. With nothing plugged in, the
port does nothing.

It is chained after the Amiga's own layers (`amiga_vamiga_session`, the last) and adapts a copy of its own, used by the CD32 alone: no
stamp and no build of the Amiga 500 and 1200 depends on it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import amiga_vamiga_session

_NOTE = 'Retro-Recomp modification (MPL-2.0, like this file)'
_AKIKO = 'rr_akiko_bus.read && (addr >> 16) == 0xB8'
_PORT_32 = '     * two word transfers behind its back.\n     */\n'

REPLACEMENTS = [
    ('Components/Memory/Memory.h',
     'class Memory final : public SubComponent',
     f'// {_NOTE}: the Amiga CD32\'s Akiko, plugged in by the host\n'
     '// (native/amiga_cd32). Nothing plugged in: every function is null and the machine is the one without it.\n'
     'struct RrAkikoBus {\n'
     '    void *self;\n'
     '    u32 (*read)(void *self, u32 addr, int size, bool strobe);\n'
     '    void (*write)(void *self, u32 addr, int size, u32 value);\n'
     '    void (*line)(void *self);\n'
     '    bool (*irq)(void *self);\n'
     '    void (*reset)(void *self);\n'
     '};\n'
     'extern RrAkikoBus rr_akiko_bus;\n\n'
     'class Memory final : public SubComponent'),
    ('Components/Memory/Memory.cpp',
     'template<> u8\nMemory::peek8 <Accessor::CPU> (u32 addr)\n{\n    addr &= 0xFFFFFF;\n',
     f'// {_NOTE}\nRrAkikoBus rr_akiko_bus {{}};\n\n'
     'template<> u8\nMemory::peek8 <Accessor::CPU> (u32 addr)\n{\n    addr &= 0xFFFFFF;\n'
     f'    if ({_AKIKO}) return u8(rr_akiko_bus.read(rr_akiko_bus.self, addr, 1, true));   // {_NOTE}\n'),
    ('Components/Memory/Memory.cpp',
     'template<> u16\nMemory::peek16 <Accessor::CPU> (u32 addr)\n{\n    addr &= 0xFFFFFF;\n',
     'template<> u16\nMemory::peek16 <Accessor::CPU> (u32 addr)\n{\n    addr &= 0xFFFFFF;\n'
     f'    if ({_AKIKO}) return u16(rr_akiko_bus.read(rr_akiko_bus.self, addr, 2, true));   // {_NOTE}\n'),
    ('Components/Memory/Memory.cpp',
     'template<> u16\nMemory::spypeek16 <Accessor::CPU> (u32 addr) const\n{\n    addr &= 0xFFFFFF;\n',
     'template<> u16\nMemory::spypeek16 <Accessor::CPU> (u32 addr) const\n{\n    addr &= 0xFFFFFF;\n'
     f'    if ({_AKIKO}) return u16(rr_akiko_bus.read(rr_akiko_bus.self, addr, 2, false));   // {_NOTE}\n'),
    # Akiko answers a long word in one access (a 32-bit port, as the converter needs).
    ('Components/Memory/Memory.cpp',
     '    if (config.busWidth == 32) {\n        \n',
     f'    if (rr_akiko_bus.read && (addr >> 16 & 0xFF) == 0xB8) return moira::DSACK_32;   // {_NOTE}\n'
     '    if (config.busWidth == 32) {\n        \n'),
    ('Components/Memory/Memory.cpp',
     _PORT_32,
     _PORT_32 + f'    if ({_AKIKO}) return rr_akiko_bus.read(rr_akiko_bus.self, addr, 4, true);   // {_NOTE}\n'),
    ('Components/Memory/Memory.cpp',
     'template<> void\nMemory::poke8 <Accessor::CPU> (u32 addr, u8 value)\n{\n    addr &= 0xFFFFFF;\n',
     'template<> void\nMemory::poke8 <Accessor::CPU> (u32 addr, u8 value)\n{\n    addr &= 0xFFFFFF;\n'
     f'    if ({_AKIKO}) {{ rr_akiko_bus.write(rr_akiko_bus.self, addr, 1, value); return; }}   // {_NOTE}\n'),
    ('Components/Memory/Memory.cpp',
     'template<> void\nMemory::poke16 <Accessor::CPU> (u32 addr, u16 value)\n{\n    addr &= 0xFFFFFF;\n',
     'template<> void\nMemory::poke16 <Accessor::CPU> (u32 addr, u16 value)\n{\n    addr &= 0xFFFFFF;\n'
     f'    if ({_AKIKO}) {{ rr_akiko_bus.write(rr_akiko_bus.self, addr, 2, value); return; }}   // {_NOTE}\n'),
    ('Components/Memory/Memory.cpp',
     '    // See peek32: a 32 bit port accepts the longword in a single bus cycle\n',
     f'    if ({_AKIKO}) {{ rr_akiko_bus.write(rr_akiko_bus.self, addr, 4, value); return; }}   // {_NOTE}\n'
     '    // See peek32: a 32 bit port accepts the longword in a single bus cycle\n'),
    # The level 2 interrupt: one line, held by CIA-A or by Akiko.
    ('Components/Paula/PaulaRegs.cpp',
     '    if (ciaa.getIrq() == 0) SET_BIT(intreq, 3);\n',
     '    if (ciaa.getIrq() == 0) SET_BIT(intreq, 3);\n'
     f'    if (rr_akiko_bus.irq && rr_akiko_bus.irq(rr_akiko_bus.self)) SET_BIT(intreq, 3);   // {_NOTE}\n'),
    ('Components/Agnus/Agnus.cpp',
     'Agnus::hsyncHandler()\n{\n    assert(pos.h == 0x12);\n',
     'Agnus::hsyncHandler()\n{\n    assert(pos.h == 0x12);\n'
     f'    if (rr_akiko_bus.line) rr_akiko_bus.line(rr_akiko_bus.self);   // {_NOTE}\n'),
    ('Components/CPU/CPU.cpp',
     '            amiga.softReset();\n',
     f'            if (rr_akiko_bus.reset) rr_akiko_bus.reset(rr_akiko_bus.self);   // {_NOTE}\n'
     '            amiga.softReset();\n'),
]

MARKER = 'rr-cd32.json'      # inside Core/, so it goes when `amiga_vamiga.adapt` makes the folder again


def adaptation_digest() -> str:
    """What the adapted tree depends on: the Amiga's layers and the replacements of this module."""
    value = hashlib.sha256(b'amiga-cd32-vamiga\0' + amiga_vamiga_session.adaptation_digest().encode())
    for rel, old, new in REPLACEMENTS:
        value.update(b'\0' + rel.encode() + b'\0' + old.encode() + b'\0' + new.encode())
    return value.hexdigest()


def adapt(checkout: Path, target: Path) -> Path:
    """`amiga_vamiga_session.adapt`, then the replacements of this module; returns the adapted Core folder. `target` is the CD32's own:
    never the Amiga's, whose Core has no such port. A tree made for another digest is made again, never patched twice."""
    digest = adaptation_digest()
    core = target / 'Core'
    try:
        if json.loads((core / MARKER).read_text(encoding='utf-8')).get('adaptation') == digest:
            return core
    except (OSError, ValueError):
        pass
    (core / amiga_vamiga_session.MARKER).unlink(missing_ok=True)      # the layers below are made again too
    core = amiga_vamiga_session.adapt(checkout, target)
    for rel, old, new in REPLACEMENTS:
        path = core / rel
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'vAmiga {rel}: the pinned text was not found exactly once.')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
    (core / MARKER).write_text(json.dumps({'adaptation': digest, 'replacements': len(REPLACEMENTS)}) + '\n', encoding='utf-8')
    return core
