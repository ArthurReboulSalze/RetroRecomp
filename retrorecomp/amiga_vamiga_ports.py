"""The control-port changes to the adapted vAmiga Core (MIT script; the files it changes stay MPL-2.0).

vAmiga's joystick has buttons 1 to 3 only. The CD32 pad (seven buttons: blue, red, yellow, green, forward, reverse, play) is a
joystick whose buttons a program reads one by one, as lowlevel.library's ReadJoyPort does for the CD32 installs that name it:

- the program drives pin 5 of the port low through POTGO (output enable set, data 0): the pad's shift register then holds the
  buttons it loaded while pin 5 was high or floating;
- it reads pin 9 through POTGOR (POTINP), then clocks pin 6, driven as an output of CIA-A (DDRA bit 6 for port 1, bit 7 for port
  2): each fall of the clock from high to low moves the register one place;
- the bits come in that order, a pressed button low, then a high bit and low bits after it, which is how lowlevel tells a CD32 pad
  from a joystick (a joystick's pin 9 stays high for its nine reads, unless its second button is held);
- with pin 5 high or floating, the pad is a two-button joystick: red on pin 6, blue on pin 9.

The order, the clock's edge and the bits after the buttons follow the pad's documented behaviour as WinUAE models it; this file is
our own code. The pad is off by default: then nothing here changes what the machine does (every new branch tests `rrCd32` first),
so a path cannot notice it, as with `amiga_vamiga_display`. The pad is kept outside the generator pins and may only touch the
files of `PORT_FILES`: the joystick's own, CIA-A's port A update and Paula's POTGO write (one call each to the joystick).
`tests/test_amiga_cd32_pad.py` holds that line; `tools/amiga_cd32_pad_selftest.py` reads the seven buttons through an authored
68000 program on both ports and both models.

The build stamp moves with them (`adaptation_digest`, chained after the display's; the session's is chained after this one).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import amiga_vamiga_display

# The only files a replacement of this module may change: the joystick's own, and one call each in CIA-A's port A update and
# Paula's POTGO write.
PORT_FILES = ('Peripherals/Joystick/Joystick.h', 'Peripherals/Joystick/Joystick.cpp', 'Components/CIA/CIA.cpp',
              'Components/Paula/PaulaRegs.cpp')

_NOTE = 'Retro-Recomp modification (MPL-2.0, like this file)'

REPLACEMENTS = [
    # The pad's state: the host's choice and the five buttons a joystick lacks (input, as `button`: not in a snapshot), the shift
    # register's place and the two lines it follows (machine state: in a snapshot, so a load goes on mid-read).
    ('Peripherals/Joystick/Joystick.h',
     '    bool button3 = false;\n',
     '    bool button3 = false;\n\n'
     f'    // {_NOTE}: the CD32 pad (amiga_vamiga_ports.py).\n'
     '    bool rrCd32Held[5] = {};     // yellow, green, forward, reverse, play (red is `button`, blue `button2`)\n'
     '    isize rrShift = 8;           // the shift register\'s place: 8 blue, 7 red ... 2 play, 1 a high bit, 0 low bits\n'
     '    bool rrClockHigh = false;    // pin 6 driven high by CIA-A at the last update of its port A\n'
     '    bool rrWasSerial = false;    // pin 5 driven low through POTGO at the last write\n'),
    ('Peripherals/Joystick/Joystick.h',
     '        CLONE(nextAutofireReleaseFrame)\n',
     '        CLONE(nextAutofireReleaseFrame)\n'
     '        CLONE(rrCd32)\n        CLONE_ARRAY(rrCd32Held)\n        CLONE(rrShift)\n        CLONE(rrClockHigh)\n        CLONE(rrWasSerial)\n'),
    ('Peripherals/Joystick/Joystick.h',
     '        if (isResetter(worker)) {\n\n            worker\n\n            << button\n',
     f'        // {_NOTE}: the CD32 pad\'s register, in a snapshot and reset with the machine.\n'
     '        worker\n        << rrShift\n        << rrClockHigh\n        << rrWasSerial;\n\n'
     '        if (isResetter(worker)) {\n\n            worker\n\n            << button\n'),
    ('Peripherals/Joystick/Joystick.h',
     '    void eofHandler();\n',
     '    void eofHandler();\n\n'
     f'    // {_NOTE}: the CD32 pad. `rrCd32` is the host\'s choice (off: a joystick, as before); the host sets the held\n'
     '    // buttons as it sets the others; CIA-A and Paula report their lines.\n'
     '    bool rrCd32 = false;\n'
     '    void rrSetCd32Held(const bool held[5]) { for (int i = 0; i < 5; i++) rrCd32Held[i] = held[i]; }\n'
     '    bool rrSerial() const;\n'
     '    bool rrPin9Low() const;\n'
     '    void rrCd32Potgo();\n'
     '    void rrCd32Clock(u8 pra, u8 ddra);\n'),
    # A load brings the buttons back released, as the others (the host presses them again).
    ('Peripherals/Joystick/Joystick.cpp',
     '    button = false;\n    axisX = 0;\n    axisY = 0;\n}\n',
     '    button = false;\n    axisX = 0;\n    axisY = 0;\n'
     f'    for (auto &held : rrCd32Held) held = false;   // {_NOTE}\n}}\n'),
    # Pin 9 in serial mode: the register's bit; pin 5 is left as Paula reads it (the program drives it).
    ('Peripherals/Joystick/Joystick.cpp',
     '    u16 maskM = port.isPort1() ? 0x0100 : 0x1000;\n\n    if (button2) {\n',
     '    u16 maskM = port.isPort1() ? 0x0100 : 0x1000;\n\n'
     f'    // {_NOTE}: a CD32 pad in serial mode puts its register\'s bit on pin 9.\n'
     '    if (rrCd32 && rrSerial()) {\n'
     '        if (rrPin9Low()) potgo &= ~maskR; else potgo |= maskR;\n'
     '        return;\n'
     '    }\n\n'
     '    if (button2) {\n'),
    # Pin 6 in serial mode is CIA-A's clock: the pad does not pull it.
    ('Peripherals/Joystick/Joystick.cpp',
     '    if (button) pra &= ~mask;\n',
     f'    if (button && !(rrCd32 && rrSerial())) pra &= ~mask;   // {_NOTE}: in serial mode pin 6 is the clock\n'),
    ('Peripherals/Joystick/Joystick.cpp',
     'void\nJoystick::eofHandler()\n{\n',
     f'// {_NOTE}: the CD32 pad (amiga_vamiga_ports.py).\n'
     '// Serial mode: pin 5 is an output of POTGO, driven low.\n'
     'bool\nJoystick::rrSerial() const\n{\n'
     '    u16 out = port.isPort1() ? 0x0200 : 0x2000;\n'
     '    u16 dat = port.isPort1() ? 0x0100 : 0x1000;\n\n'
     '    return (paula.potgo & out) && !(paula.potgo & dat);\n'
     '}\n\n'
     '// The level of pin 9 the register gives at its place: a pressed button low, then a high bit, then low bits.\n'
     'bool\nJoystick::rrPin9Low() const\n{\n'
     '    if (rrShift >= 2) {\n\n'
     '        isize at = 8 - rrShift;\n'
     '        return at == 0 ? button2 : at == 1 ? button : rrCd32Held[at - 2];\n'
     '    }\n'
     '    return rrShift == 0;\n'
     '}\n\n'
     '// A write to POTGO: going into serial mode, the register holds the buttons it loaded (from its first place); out of it, it\n'
     '// loads them again.\n'
     'void\nJoystick::rrCd32Potgo()\n{\n'
     '    if (!rrCd32) return;\n\n'
     '    bool serial = rrSerial();\n'
     '    if (!serial || !rrWasSerial) rrShift = 8;\n'
     '    rrWasSerial = serial;\n'
     '}\n\n'
     '// CIA-A\'s port A changed: pin 6 (port 1) or 7 (port 2) driven from high to low moves the register one place in serial mode.\n'
     'void\nJoystick::rrCd32Clock(u8 pra, u8 ddra)\n{\n'
     '    if (!rrCd32) return;\n\n'
     '    u8 mask = port.isPort1() ? 0x40 : 0x80;\n'
     '    bool high = (ddra & mask) && (pra & mask);\n'
     '    bool low = (ddra & mask) && !(pra & mask);\n\n'
     '    if (low && rrClockHigh && rrSerial() && rrShift > 0) rrShift--;\n'
     '    rrClockHigh = high;\n'
     '}\n\n'
     'void\nJoystick::eofHandler()\n{\n'),
    ('Components/CIA/CIA.cpp',
     'CIAA::updatePA()\n{\n    u8 oldpa = pa;\n    pa = computePA();\n',
     'CIAA::updatePA()\n{\n    u8 oldpa = pa;\n    pa = computePA();\n\n'
     f'    // {_NOTE}: a CD32 pad\'s clock (amiga_vamiga_ports.py).\n'
     '    controlPort1.joystick.rrCd32Clock(pra, ddra);\n'
     '    controlPort2.joystick.rrCd32Clock(pra, ddra);\n'),
    ('Components/Paula/PaulaRegs.cpp',
     '    potgo = value;\n\n    // Take care of bits that are configured as outputs\n',
     '    potgo = value;\n\n'
     f'    // {_NOTE}: a CD32 pad\'s mode (amiga_vamiga_ports.py).\n'
     '    controlPort1.joystick.rrCd32Potgo();\n'
     '    controlPort2.joystick.rrCd32Potgo();\n\n'
     '    // Take care of bits that are configured as outputs\n'),
]

MARKER = 'rr-ports.json'      # inside Core/, so it goes when `amiga_vamiga.adapt` makes the folder again


def adaptation_digest() -> str:
    """What the adapted tree depends on: the display layer's digest (which holds `amiga_vamiga`'s) and the replacements of this module."""
    value = hashlib.sha256(b'amiga-vamiga-ports\0' + amiga_vamiga_display.adaptation_digest().encode())
    for rel, old, new in REPLACEMENTS:
        value.update(b'\0' + rel.encode() + b'\0' + old.encode() + b'\0' + new.encode())
    return value.hexdigest()


def adapt(checkout: Path, target: Path) -> Path:
    """`amiga_vamiga_display.adapt`, then the replacements of this module; returns the adapted Core folder. Done once per digest: a tree
    made for another digest is made again from the checkout, never patched twice."""
    digest = adaptation_digest()
    core = target / 'Core'
    try:
        if json.loads((core / MARKER).read_text(encoding='utf-8')).get('adaptation') == digest:
            return core
    except (OSError, ValueError):
        pass
    (core / amiga_vamiga_display.MARKER).unlink(missing_ok=True)      # the layer below is made again too
    (target / 'ready.json').unlink(missing_ok=True)
    core = amiga_vamiga_display.adapt(checkout, target)
    for rel, old, new in REPLACEMENTS:
        path = core / rel
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'vAmiga {rel}: the pinned text was not found exactly once.')
        path.write_text(text.replace(old, new), encoding='utf-8', newline='\n')
    (core / MARKER).write_text(json.dumps({'adaptation': digest, 'replacements': len(REPLACEMENTS)}) + '\n', encoding='utf-8')
    return core
