"""ZX Spectrum snapshots as the converter reads them (docs/ZX_SPECTRUM.md): `.z80` (versions 1, 2 and 3), `.sna` (48K and
128K) and `.szx` (Spectaculator's ZX-State), from a file or from a ZIP holding exactly one. MIT, our own code, written from
the public format descriptions (the World of Spectrum `.z80` reference, the `.sna` layout and Spectaculator's ZX-State
documentation); no GPL code was used.

A snapshot is the machine's RAM and registers at one moment, saved after the game had loaded: no tape loader runs here.
It holds no ROM (the converter adds the Spectrum ROM, retrorecomp/zxs_roms.py). The reader refuses, with a sentence, what
it cannot model yet: the +2A and +3, the Pentagon, Scorpion, SamRam, Timex and Didaktik machines, a snapshot taken with
the Interface 1 or the TR-DOS ROM paged in, one that carries a ROM page of its own, and any file whose blocks do not
decode to whole 16 KiB pages.

Memory is given as the 128K's eight RAM banks of 16 KiB (`banks`): a 48K snapshot fills banks 5, 2 and 0 (the RAM at
4000h, 8000h and C000h, as a 128K maps them at reset), a 16K one bank 5 only. Nothing here is a ROM byte or a game byte
kept in the repository; the tests build their snapshots themselves.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from pathlib import Path

EXTENSIONS = ('.z80', '.sna', '.szx')
# Disk images of the Spectrum's interfaces: recognised to be refused with a sentence (a +3 disk is a `.dsk`, shared with the CPC:
# is_plus3_disk).
DISK_EXTENSIONS = ('.trd', '.scl')
PAGE = 0x4000
# The largest snapshot read: a 128K `.z80` stored uncompressed is 8 pages of 16 KiB plus 3 bytes each and an 87-byte
# header; a 128K `.sna` with a duplicated bank is 147,487 bytes. 192 KiB covers both with room for odd headers.
MAX_BYTES = 0x30000
# A `.szx` may carry the tape it was loaded from beside the memory.
SZX_MAX_BYTES = 0x100000
SNA48_BYTES = 27 + 3 * PAGE                 # 49,179
SNA128_BYTES = (SNA48_BYTES + 4 + 5 * PAGE, SNA48_BYTES + 4 + 6 * PAGE)   # 131,103 and 147,487

# The machines the converter models: the snapshot's own hardware word is kept beside it (`hardware`).
MODELS = ('16k', '48k', '128k')
# `.z80` hardware mode (byte 34) by header version: the model, or None when it is a machine the converter refuses.
# Version 2: 0 48K, 1 48K + Interface 1, 2 SamRam, 3 128K, 4 128K + Interface 1. Version 3: 0 48K, 1 48K + Interface 1,
# 2 SamRam, 3 48K + M.G.T., 4 128K, 5 128K + Interface 1, 6 128K + M.G.T.; and the extensions other tools write: 7 and 8
# +3, 9 Pentagon 128, 10 Scorpion 256, 11 Didaktik Kompakt, 12 +2, 13 +2A, 14 TC2048, 15 TC2068, 128 TS2068.
_Z80_V2_MODES = {0: ('48k', '48K'), 1: ('48k', '48K + Interface 1'), 2: (None, 'SamRam'), 3: ('128k', '128K'),
                 4: ('128k', '128K + Interface 1'), 7: (None, '+3'), 8: (None, '+3'), 9: (None, 'Pentagon 128'),
                 10: (None, 'Scorpion 256'), 11: (None, 'Didaktik Kompakt'), 12: ('128k', '+2'), 13: (None, '+2A'),
                 14: (None, 'TC2048'), 15: (None, 'TC2068'), 128: (None, 'TS2068')}
_Z80_V3_MODES = {**_Z80_V2_MODES, 3: ('48k', '48K + M.G.T.'), 4: ('128k', '128K'), 5: ('128k', '128K + Interface 1'),
                 6: ('128k', '128K + M.G.T.')}
# The joystick the snapshot was saved for (byte 29, bits 6-7).
JOYSTICKS = ('cursor', 'kempston', 'sinclair-left', 'sinclair-right')


@dataclass(frozen=True)
class Snapshot:
    """One snapshot: the file's bytes and their SHA-256 (the game's identity), the model and what the machine held."""
    path: Path
    data: bytes
    sha256: str
    format: str                  # 'z80' or 'sna'
    version: int                 # 1, 2 or 3 for a .z80; 0 for a .sna
    model: str                   # one of MODELS
    hardware: str                # the snapshot's own word for the machine ('48K', '+2', '128K + Interface 1'...)
    registers: dict              # af bc de hl af_ bc_ de_ hl_ ix iy sp pc i r iff1 iff2 im
    border: int
    port_7ffd: int | None        # the last value written to 7FFDh (128K), None on a 48K
    ay_select: int | None        # the AY register selected and the sixteen registers (128K .z80 v2/v3), None otherwise
    ay_registers: tuple | None
    joystick: str | None         # one of JOYSTICKS for a .z80, None for a .sna (it does not say)
    tstates: int | None          # T-states into the frame (.z80 v3), None when the file does not say
    banks: dict = field(repr=False)   # RAM bank number -> 16 KiB
    member: str = ''             # the snapshot's name inside a ZIP, '' for a file

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def game_key(self) -> str:
        return self.sha256

    def metadata(self) -> dict:
        return {'path': str(self.path), 'member': self.member, 'bytes': self.size, 'sha256': self.sha256,
                'format': self.format, 'version': self.version, 'model': self.model, 'hardware': self.hardware,
                'joystick': self.joystick, 'banks': sorted(self.banks)}


class Refused(ValueError):
    """A file the converter recognises as the Spectrum's and does not convert: `str()` is the English sentence, `refusal` the
    interface string the window shows on the file's row (retrorecomp/i18n.py, eight languages)."""

    def __init__(self, refusal: str, message: str):
        super().__init__(message)
        self.refusal = refusal


def limit_of(suffix: str) -> int:
    return SZX_MAX_BYTES if suffix == '.szx' else MAX_BYTES


def is_plus3_disk(data: bytes) -> bool:
    """True for a `.dsk` in the +3's layout (also the Amstrad PCW's): track 0 holds nine 512-byte sectors numbered 1 to 9, where
    the CPC's formats number them C1h..C9h or 41h..49h, or hold eight. The shared identification of `.dsk` asks this."""
    if len(data) < 0x200 or not data.startswith((b'MV - CPC', b'EXTENDED')) or data[0x100:0x10A] != b'Track-Info':
        return False
    count = data[0x115]
    if count != 9:
        return False
    sectors = [data[0x118 + 8 * i:0x120 + 8 * i] for i in range(count)]
    return sorted(s[2] for s in sectors if len(s) == 8) == list(range(1, 10)) and all(s[3] == 2 for s in sectors)


def _word(data: bytes, at: int) -> int:
    return data[at] | data[at + 1] << 8


def _rle(stream: bytes, size: int | None, end_marker: bool, name: str) -> bytes:
    """The `.z80` compression: ED ED nn bb is nn times bb; version 1 ends at 00 ED ED 00. `size` is what it must give."""
    out = bytearray()
    at, length = 0, len(stream)
    while at < length:
        if end_marker and stream[at:at + 4] == b'\x00\xED\xED\x00':
            at = length
            break
        if stream[at] == 0xED and at + 1 < length and stream[at + 1] == 0xED:
            if at + 3 >= length:
                raise ValueError(f'{name}: a compressed block ends inside a repeat.')
            out += bytes((stream[at + 3],)) * stream[at + 2]
            at += 4
        else:
            out.append(stream[at])
            at += 1
        if size is not None and len(out) > size:
            raise ValueError(f'{name}: a compressed block decodes to more than {size} bytes.')
    if size is not None and len(out) != size:
        raise ValueError(f'{name}: a compressed block decodes to {len(out)} bytes, not {size}.')
    return bytes(out)


def _z80(data: bytes, name: str) -> dict:
    if len(data) < 30:
        raise ValueError(f'{name}: too short for a .z80 header.')
    flags = data[12] if data[12] != 0xFF else 1          # 255 means 1 (the format's own rule)
    info = data[29]
    regs = {'af': data[0] << 8 | data[1], 'bc': _word(data, 2), 'hl': _word(data, 4), 'pc': _word(data, 6),
            'sp': _word(data, 8), 'i': data[10], 'r': (data[11] & 0x7F) | (flags & 1) << 7, 'de': _word(data, 13),
            'bc_': _word(data, 15), 'de_': _word(data, 17), 'hl_': _word(data, 19),
            'af_': data[21] << 8 | data[22], 'iy': _word(data, 23), 'ix': _word(data, 25),
            'iff1': int(bool(data[27])), 'iff2': int(bool(data[28])), 'im': info & 3}
    found = {'registers': regs, 'border': flags >> 1 & 7, 'joystick': JOYSTICKS[info >> 6], 'port_7ffd': None,
             'ay_select': None, 'ay_registers': None, 'tstates': None}
    if regs['im'] == 3:
        raise ValueError(f'{name}: interrupt mode 3 is not a Z80 mode; the header is damaged.')
    if regs['pc']:                                      # version 1: a 48K, its RAM right after the header
        # Bit 4 of byte 12 ("SamRom switched in") means something only on a SamRam, which a version 1 file cannot be: 20 of
        # the 137 version 1 files of the maintainer's library set it on plain 48K snapshots (Manic Miner among them).
        body = data[30:]
        ram = _rle(body, 3 * PAGE, True, name) if flags & 0x20 else body
        if len(ram) != 3 * PAGE:
            raise ValueError(f'{name}: a version 1 .z80 holds 48 KiB of RAM; this one holds {len(ram)} bytes.')
        found.update(version=1, model='48k', hardware='48K',
                     banks={5: ram[:PAGE], 2: ram[PAGE:2 * PAGE], 0: ram[2 * PAGE:]})
        return found
    if len(data) < 32:
        raise ValueError(f'{name}: too short for a .z80 extended header.')
    extra = _word(data, 30)
    version = {23: 2, 54: 3, 55: 3}.get(extra)
    if version is None or len(data) < 32 + extra:
        raise ValueError(f'{name}: unknown .z80 extended header ({extra} bytes).')
    header = data[:32 + extra]
    regs['pc'] = _word(header, 32)
    mode = header[34]
    model, hardware = (_Z80_V2_MODES if version == 2 else _Z80_V3_MODES).get(mode, (None, f'hardware {mode}'))
    modified = bool(header[37] & 0x80)
    if model == '48k' and modified:
        model, hardware = '16k', '16K'
    elif model == '128k' and modified:
        hardware = '+2'                                   # the modified-hardware bit turns a 128K into a +2
    if model is None:
        raise _machine(name, hardware)
    if 'Interface 1' in hardware and header[36] == 0xFF:
        raise _paged(name, 'the Interface 1 ROM')
    if model == '128k':
        found['port_7ffd'] = header[35]
    if header[37] & 0x04 or model == '128k':
        found['ay_select'] = header[38] & 0x0F
        found['ay_registers'] = tuple(header[39:55])
    if version == 3:
        low, high = _word(header, 55), header[57]
        # The high counter is 3 just after the interrupt and counts quarters of a frame; the low one counts down from
        # 17471 (17726 on a 128K) inside each quarter: 69,888 (70,908) T-states a frame.
        quarter = 17727 if model == '128k' else 17472
        if low < quarter and high < 4:
            found['tstates'] = ((high + 1) % 4 + 1) * quarter - (low + 1)
    banks: dict[int, bytes] = {}
    at = len(header)
    while at < len(data):
        if at + 3 > len(data):
            raise ValueError(f'{name}: a memory block header is cut.')
        length, page = _word(data, at), data[at + 2]
        at += 3
        stored = PAGE if length == 0xFFFF else length
        if at + stored > len(data):
            raise ValueError(f'{name}: a memory block is cut.')
        block = data[at:at + stored]
        at += stored
        memory = block if length == 0xFFFF else _rle(block, PAGE, False, name)
        if page < 3:
            raise _paged(name, f'a ROM page of its own (page {page})')
        if model == '128k':
            bank = page - 3 if page <= 10 else None
        else:
            bank = {8: 5, 4: 2, 5: 0}.get(page)
        if bank is None:
            raise ValueError(f'{name}: memory page {page} does not exist on the {hardware}.')
        if bank in banks:
            raise ValueError(f'{name}: memory page {page} is stored twice.')
        banks[bank] = memory
    needed = {'16k': {5}, '48k': {5, 2, 0}, '128k': set(range(8))}[model]
    if not needed <= set(banks):
        raise ValueError(f'{name}: memory pages are missing for the {hardware} '
                         f'(RAM banks {", ".join(str(b) for b in sorted(needed - set(banks)))}).')
    if model == '16k':
        banks = {5: banks[5]}                             # what a 16K never had is not memory
    found.update(version=version, model=model, hardware=hardware, banks=banks)
    return found


def _sna(data: bytes, name: str) -> dict:
    if len(data) != SNA48_BYTES and len(data) not in SNA128_BYTES:
        raise ValueError(f'{name}: {len(data)} bytes is not the size of a 48K or a 128K .sna.')
    regs = {'i': data[0], 'hl_': _word(data, 1), 'de_': _word(data, 3), 'bc_': _word(data, 5), 'af_': _word(data, 7),
            'hl': _word(data, 9), 'de': _word(data, 11), 'bc': _word(data, 13), 'iy': _word(data, 15),
            'ix': _word(data, 17), 'iff1': int(bool(data[19] & 4)), 'iff2': int(bool(data[19] & 4)), 'r': data[20],
            'af': _word(data, 21), 'sp': _word(data, 23), 'im': data[25]}
    if regs['im'] > 2:
        raise ValueError(f'{name}: interrupt mode {regs["im"]} is not a Z80 mode; the header is damaged.')
    ram = data[27:SNA48_BYTES]
    found = {'registers': regs, 'border': data[26] & 7, 'joystick': None, 'ay_select': None, 'ay_registers': None,
             'tstates': None, 'version': 0}
    if len(data) == SNA48_BYTES:
        banks = {5: ram[:PAGE], 2: ram[PAGE:2 * PAGE], 0: ram[2 * PAGE:]}
        sp = regs['sp']
        if sp < 0x4000 or sp > 0xFFFE:
            raise ValueError(f'{name}: the stack pointer of a 48K .sna is outside RAM; the PC cannot be read.')

        def byte(address: int) -> int:
            return banks[{1: 5, 2: 2, 3: 0}[address >> 14]][address & 0x3FFF]
        regs['pc'] = byte(sp) | byte(sp + 1) << 8         # a 48K .sna keeps its PC on the stack (RETN)
        regs['sp'] = (sp + 2) & 0xFFFF
        found.update(model='48k', hardware='48K', port_7ffd=None, banks=banks)
        return found
    tail = data[SNA48_BYTES:]
    regs['pc'] = _word(tail, 0)
    port = tail[2]
    if tail[3]:
        raise _paged(name, 'the TR-DOS ROM')
    paged = port & 7
    banks = {5: ram[:PAGE], 2: ram[PAGE:2 * PAGE], paged: ram[2 * PAGE:]}
    rest = [bank for bank in range(8) if bank not in (5, 2, paged)]
    if len(tail) - 4 != len(rest) * PAGE:
        raise ValueError(f'{name}: a 128K .sna with bank {paged} paged holds {len(rest)} more banks; the size disagrees.')
    for index, bank in enumerate(rest):
        banks[bank] = tail[4 + index * PAGE:4 + (index + 1) * PAGE]
    found.update(model='128k', hardware='128K', port_7ffd=port, banks=banks)
    return found


def _machine(name: str, hardware: str) -> Refused:
    return Refused('zxs_refused_machine', f'{name}: a snapshot of the {hardware}, a machine the converter does not convert yet '
                                          '(16K, 48K, 128K and +2 only).')


def _paged(name: str, what: str) -> Refused:
    return Refused('zxs_refused_paged', f'{name}: saved with {what} in use, which the converter does not model (it runs the '
                                        'original Spectrum ROM only).')


# `.szx` (ZX-State 1.x, spectaculator.com/docs/zx-state): machine ids, and the joystick of the JOY or KEYB block as the converter
# names it (Sinclair 1 is the keys 6-0, Sinclair 2 the keys 1-5; the others have no pad of their own here).
_SZX_MACHINES = {0: ('16k', '16K'), 1: ('48k', '48K'), 2: ('128k', '128K'), 3: ('128k', '+2'), 4: (None, '+2A'), 5: (None, '+3'),
                 6: (None, '+3e'), 7: (None, 'Pentagon 128'), 8: (None, 'TC2048'), 9: (None, 'TC2068'), 10: (None, 'Scorpion 256'),
                 11: (None, 'Spectrum SE'), 12: (None, 'TS2068'), 13: (None, 'Pentagon 512'), 14: (None, 'Pentagon 1024'),
                 15: (None, 'NTSC 48K'), 16: (None, '128Ke')}
_SZX_JOYSTICKS = {0: 'kempston', 2: 'cursor', 3: 'sinclair-right', 4: 'sinclair-left'}


def _damaged(name: str, what: str) -> Refused:
    return Refused('zxs_refused_damaged', f'{name}: {what}.')


def _szx_blocks(data: bytes, name: str):
    at = 8
    while at < len(data):
        if at + 8 > len(data):
            raise _damaged(name, 'the .szx ends inside a block header')
        size = int.from_bytes(data[at + 4:at + 8], 'little')
        if at + 8 + size > len(data):
            raise _damaged(name, 'the .szx ends inside a block')
        yield data[at:at + 4], data[at + 8:at + 8 + size]
        at += 8 + size


def _szx_page(body: bytes, name: str) -> tuple[int, bytes]:
    import zlib
    if len(body) < 3:
        raise _damaged(name, 'a memory block of the .szx is cut')
    page, memory = body[2], body[3:]
    if _word(body, 0) & 1:
        stream = zlib.decompressobj()
        try:
            memory = stream.decompress(memory, PAGE + 1)
        except zlib.error:
            raise _damaged(name, 'a compressed memory block of the .szx does not decode') from None
        if not stream.eof:
            raise _damaged(name, 'a compressed memory block of the .szx is cut or too long')
    if len(memory) != PAGE:
        raise _damaged(name, f'a memory block of the .szx holds {len(memory)} bytes, not {PAGE}')
    return page, memory


def _szx(data: bytes, name: str) -> dict:
    if len(data) < 8 or data[:4] != b'ZXST' or data[4] != 1:
        raise _damaged(name, 'not a ZX-State (.szx) snapshot of version 1')
    model, hardware = _SZX_MACHINES.get(data[6], (None, f'machine {data[6]}'))
    if model is None:
        raise _machine(name, hardware)
    z80 = spcr = ay = None
    banks: dict[int, bytes] = {}
    joystick = keyboard_joystick = None
    swapped = False                                       # libspectrum 0.5.0 and older wrote A before F
    for block, body in _szx_blocks(data, name):
        if block == b'CRTR':
            found = re.search(rb'libspectrum: (\d+)\.(\d+)\.(\d+)', body[36:])
            if found:
                version = tuple(int(part) for part in found.groups())
                swapped = version <= (0, 5, 0)
        elif block == b'Z80R':
            if len(body) < 37:
                raise _damaged(name, 'the processor block of the .szx is cut')
            z80 = body
        elif block == b'SPCR' and len(body) >= 8:
            spcr = body
        elif block == b'RAMP':
            page, memory = _szx_page(body, name)
            if page in banks:
                raise _damaged(name, f'memory page {page} is stored twice')
            banks[page] = memory
        elif block == b'AY\0\0' and len(body) >= 18:
            ay = body
        elif block == b'JOY\0' and len(body) >= 6:
            joystick = _SZX_JOYSTICKS.get(body[4])
        elif block == b'KEYB' and len(body) >= 5:
            keyboard_joystick = _SZX_JOYSTICKS.get(body[4])
        elif block == b'ROM\0':
            raise _paged(name, 'a ROM of its own')
        elif block == b'IF2R':
            raise _paged(name, 'an Interface 2 cartridge')
        elif block == b'IF1\0' and len(body) >= 2 and _word(body, 0) & 4:
            raise _paged(name, 'the Interface 1 ROM')
        elif block == b'B128' and len(body) >= 4 and int.from_bytes(body[:4], 'little') & 4:
            raise _paged(name, 'the Beta disk ROM')
    if z80 is None:
        raise _damaged(name, 'the .szx holds no processor block')
    if model == '128k' and spcr is None:
        raise _damaged(name, 'the .szx of a 128K holds no memory paging block')
    needed = {'16k': {5}, '48k': {5, 2, 0}, '128k': set(range(8))}[model]
    if set(banks) != needed:
        raise _damaged(name, f'the .szx holds the memory pages {sorted(banks)}; the {hardware} has {sorted(needed)}')

    def pair(at: int) -> int:
        return (z80[at] << 8 | z80[at + 1]) if swapped else _word(z80, at)
    regs = {'af': pair(0), 'bc': _word(z80, 2), 'de': _word(z80, 4), 'hl': _word(z80, 6), 'af_': pair(8), 'bc_': _word(z80, 10),
            'de_': _word(z80, 12), 'hl_': _word(z80, 14), 'ix': _word(z80, 16), 'iy': _word(z80, 18), 'sp': _word(z80, 20),
            'pc': _word(z80, 22), 'i': z80[24], 'r': z80[25], 'iff1': int(bool(z80[26])), 'iff2': int(bool(z80[27])),
            'im': z80[28]}
    if regs['im'] > 2:
        raise _damaged(name, f'interrupt mode {regs["im"]} is not a Z80 mode')
    cycles = int.from_bytes(z80[29:33], 'little')
    frame = 70908 if model == '128k' else 69888
    return {'registers': regs, 'border': spcr[0] & 7 if spcr else 7, 'joystick': joystick or keyboard_joystick,
            'port_7ffd': spcr[1] if model == '128k' else None,
            'ay_select': ay[1] & 0x0F if ay and model == '128k' else None,
            'ay_registers': tuple(ay[2:18]) if ay and model == '128k' else None,
            'tstates': cycles if cycles < frame else None, 'version': 1, 'model': model, 'hardware': hardware, 'banks': banks}


def _from_zip(path: Path) -> tuple[bytes, str, str]:
    import zipfile
    import zlib
    try:
        with zipfile.ZipFile(path) as bundle:
            names = [n for n in bundle.namelist() if not n.endswith('/') and Path(n).suffix.casefold() in EXTENSIONS]
            if len(names) != 1:
                raise ValueError(f'{path.name}: the ZIP must hold exactly one ZX Spectrum snapshot (.z80, .sna or .szx).')
            if bundle.getinfo(names[0]).file_size > limit_of(Path(names[0]).suffix.casefold()):
                raise ValueError(f'{path.name}: larger than any ZX Spectrum snapshot the converter reads.')
            return bundle.read(names[0]), names[0], Path(names[0]).suffix.casefold()
    except (zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as error:
        raise ValueError(f'{path.name}: not a readable ZIP ({error}).') from None


def zip_holds_snapshot(path: Path) -> bool:
    """True when a ZIP holds exactly one .z80, .sna or .szx (its names only: a ZIP of another machine is never read)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as bundle:
            return sum(Path(n).suffix.casefold() in EXTENSIONS for n in bundle.namelist() if not n.endswith('/')) == 1
    except (OSError, zipfile.BadZipFile):
        return False


def zip_holds_disk(path: Path) -> bool:
    """True when a ZIP holds one or more Spectrum disk images and nothing the converter reads (names only)."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as bundle:
            names = [n for n in bundle.namelist() if not n.endswith('/')]
    except (OSError, zipfile.BadZipFile):
        return False
    return (any(Path(n).suffix.casefold() in DISK_EXTENSIONS for n in names)
            and not any(Path(n).suffix.casefold() in EXTENSIONS + ('.tap', '.tzx') for n in names))


def disk_refusal(path) -> Refused:
    return Refused('zxs_refused_disk', f'{Path(path).name}: a Spectrum disk image; disks are not converted yet '
                                       '(snapshots and tapes only).')


def parse(data: bytes, suffix: str, name: str = 'snapshot') -> dict:
    """The fields of a snapshot from its bytes (`suffix`: '.z80' or '.sna'), or ValueError with a sentence."""
    if suffix == '.z80':
        return _z80(data, name)
    if suffix == '.sna':
        return _sna(data, name)
    if suffix == '.szx':
        return _szx(data, name)
    raise ValueError(f'{name}: not a ZX Spectrum snapshot (.z80, .sna or .szx).')


def read_snapshot(path) -> Snapshot:
    """The snapshot at `path` (.z80, .sna, .szx, or a ZIP holding one), refused with a sentence when it is none."""
    path = Path(path)
    suffix = path.suffix.casefold()
    if suffix in DISK_EXTENSIONS or suffix == '.zip' and zip_holds_disk(path):
        raise disk_refusal(path)
    if suffix == '.zip':
        data, member, suffix = _from_zip(path)
    else:
        if path.stat().st_size > limit_of(suffix):
            raise ValueError(f'{path.name}: larger than any ZX Spectrum snapshot the converter reads.')
        data, member = path.read_bytes(), ''
    found = parse(data, suffix, path.name)
    return Snapshot(path=path, data=data, sha256=hashlib.sha256(data).hexdigest(), format=suffix[1:], member=member,
                    **found)
