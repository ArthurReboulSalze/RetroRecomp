"""The Amiga CD32's changes to the adapted vAmiga Core (MIT script; the files it changes stay MPL-2.0).

vAmiga has the CD32's processor, chips, memory and extended ROM, but no Akiko. This layer gives the Core one small port
(`RrAkikoBus`, Components/Memory/Memory.h) through which native/amiga_cd32 plugs its own Akiko in: the accesses of the CPU to $B80000,
one call per line, the level 2 interrupt held while Akiko asks for it, and the CPU's RESET instruction. A quick state holds the mouse, which the Core leaves out. Two things are the console's too:
the first bit of CIA-A's port is not the ROM's overlay, as on an Amiga 500, but the mute of the CD's sound (the overlay ends when the
bit first falls and comes back only with a reset); and the internal floppy
drive can be taken away. With nothing plugged in, only the last one is there. The picture has one correction of its own (`PICTURE`).

It is chained after the Amiga's own layers (`amiga_vamiga_session`, the last) and adapts a copy of its own, used by the CD32 alone: no
stamp and no build of the Amiga 500 and 1200 depends on it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import amiga_vamiga_session

_NOTE = 'Retro-Recomp modification (MPL-2.0, like this file)'
_AKIKO = 'rr_akiko_bus.read && rr_akiko_bus.banks[addr >> 15]'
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
     '    bool heard;     // CIA-A\'s first bit: the sound of the CD is not muted\n'
     '    bool cd32;      // the two changes that are the CD32\'s alone; false: the CDTV, an Amiga 500 beside its board\n'
     '    bool banks[512];    // the banks of 32 KiB that are the host\'s\n'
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
     f'    if (rr_akiko_bus.cd32 && (addr >> 16 & 0xFF) == 0xB8) return moira::DSACK_32;   // {_NOTE}\n'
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
    # The Kickstart sets this bit to let the CD be heard: the ROM must not come back over the memory it is running with.
    ('Components/CIA/CIA.cpp',
     'void\nCIAA::updatePA()\n{\n    u8 oldpa = pa;\n    pa = computePA();\n',
     f'extern bool rr_overlay_over;    // {_NOTE}: Memory.cpp\n\n'
     'void\nCIAA::updatePA()\n{\n    u8 oldpa = pa;\n    pa = computePA();\n'
     f'    if (rr_akiko_bus.cd32 && (oldpa & ~pa & 1)) rr_overlay_over = true;   // {_NOTE}\n'
     f'    rr_akiko_bus.heard = pa & 1;   // {_NOTE}\n'),
    # No floppy drive at all: the Core refuses to take the internal one away, and the Kickstart then keeps 24 KiB of the only memory for it
    # (Super Stardust starts with less than that to spare).
    ('Peripherals/Drive/FloppyDrive.cpp',
     '            if (objid == 0 && value == false) return;\n',
     f'            // {_NOTE}: the Amiga CD32 has none.\n'),
    ('Components/Agnus/Agnus.cpp',
     'Agnus::hsyncHandler()\n{\n    assert(pos.h == 0x12);\n',
     'Agnus::hsyncHandler()\n{\n    assert(pos.h == 0x12);\n'
     f'    if (rr_akiko_bus.line) rr_akiko_bus.line(rr_akiko_bus.self);   // {_NOTE}\n'),
    ('Components/CPU/CPU.cpp',
     '            amiga.softReset();\n',
     f'            if (rr_akiko_bus.reset) rr_akiko_bus.reset(rr_akiko_bus.self);   // {_NOTE}\n'
     '            amiga.softReset();\n'),
    # The mouse in a state: the Core leaves it out, and a button's own delay then compares two times that are not of one run.
    ('utlib/include/utl/wrappers/Sticky.h',
     '    void set(T value, i64 when) {\n',
     f'    template <class W> void rrSerialize(W &worker) {{ worker << oldValue << change << newValue; }}   // {_NOTE}\n\n'
     '    void set(T value, i64 when) {\n'),
    ('Peripherals/Mouse/Mouse.h',
     '            << config.pullUpResistors;\n',
     f'            << config.pullUpResistors   // {_NOTE}: the rest\n'
     '            << mouseX << mouseY << oldMouseX << oldMouseY << targetX << targetY;\n'
     '            leftButton.rrSerialize(worker);\n            rightButton.rrSerialize(worker);\n'),
    # Where the port last saw the mouse: its counters move by the difference.
    ('Ports/ControlPort.h',
     '        << mouseCounterX\n        << mouseCounterY\n',
     f'        << mouseX << mouseY   // {_NOTE}\n        << mouseCounterX\n        << mouseCounterY\n'),
]

# Where the second playfield's colours begin (BPLCON3's PF2OF) counts from the pixel it is written at, as BPLCON4's colour XOR does. vAmiga draws a line at clock 18 of the next one and read the
# register then: a Copper that changes it at the start of each line gave every line the next one's (Dangerous Streets: the backgrounds in wrong colours down to the last line it does so).
_SWITCH_4 = ('            case Reg::BPLCON4:\n\n                state.colxor = bplam(change.value);\n                break;\n')
PICTURE = [
    ('Components/Denise/Denise.h',
     'bool ham; u8 colxor; } PFState;', f'bool ham; u8 colxor; u8 ofs2; }} PFState;   // {_NOTE}: ofs2'),
    ('Components/Denise/Denise.cpp',
     '    state.colxor = bplam(initialBplcon4);\n\n    bool dual',
     f'    state.colxor = bplam(initialBplcon4);\n    state.ofs2 = (u8)colorOffset(pf2of(initialBplcon3));   // {_NOTE}\n\n    bool dual'),
    ('Components/Denise/Denise.cpp',
     '    state.colxor = bplam(initialBplcon4);\n    const bool dual',
     '    state.colxor = bplam(initialBplcon4);\n    state.ofs2 = (u8)colorOffset(pf2of(initialBplcon3));\n    const bool dual'),
    ('Components/Denise/Denise.cpp',
     _SWITCH_4, _SWITCH_4 + f'\n            case Reg::BPLCON3:   // {_NOTE}\n\n                state.ofs2 = (u8)colorOffset(pf2of(change.value));\n                break;\n'),
    ('Components/Denise/Denise.cpp', '(u64)(dual ? (u8)colorOffset(pf2of()) : 0);', '(u64)(dual ? state.ofs2 : 0);'),
    ('Components/Denise/Denise.cpp', '                    (u64)(u8)colorOffset(pf2of());\n', '                    (u64)state.ofs2;\n'),
    ('Components/Denise/Denise.cpp', '    u8 ofs2 = (u8)colorOffset(pf2of());\n', f'    u8 ofs2 = state.ofs2;   // {_NOTE}\n'),
    ('Components/Denise/DeniseRegs.cpp',
     '    if (brdrblnk(oldValue) != brdrblnk(value)) {\n',
     f'    // {_NOTE}: at its pixel, as setBPLCON4\n'
     '    if (isAGA() && pf2of(oldValue) != pf2of(value))\n'
     '        conChanges.insert(agnus.pos.pixel() + 8, RegChange { .reg = Reg::BPLCON3, .value = value });\n\n'
     '    if (brdrblnk(oldValue) != brdrblnk(value)) {\n'),
]

MARKER = 'rr-cd32.json'      # inside Core/, so it goes when `amiga_vamiga.adapt` makes the folder again


def adaptation_digest() -> str:
    """What the adapted tree depends on: the Amiga's layers and the replacements of this module."""
    value = hashlib.sha256(b'amiga-cd32-vamiga\0' + amiga_vamiga_session.adaptation_digest().encode())
    for rel, old, new in REPLACEMENTS + PICTURE:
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
    for rel, old, new in REPLACEMENTS + PICTURE:
        path = core / rel
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'vAmiga {rel}: the pinned text was not found exactly once.')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
    (core / MARKER).write_text(json.dumps({'adaptation': digest, 'replacements': len(REPLACEMENTS + PICTURE)}) + '\n', encoding='utf-8')
    return core
