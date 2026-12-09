"""The patch formats players use for ROM hacks and translations, read by our own code (MIT).

One function per format turns (source bytes, patch bytes) into the patched bytes, or raises `PatchError` with a key the
window translates and an English sentence for the command line. Nothing here knows a machine: which file of a game a
patch applies to, and where the copy goes, is `rom_patch.py`.

Formats and the check each one makes of the dump it is given (docs: .build/next-version/rom-patches.md):

* IPS (``PATCH``): offsets and bytes, with the RLE records and the truncation extension. It carries no checksum: the
  dump is not checked, and the result says so.
* UPS (``UPS1``): XOR hunks; CRC-32 of the source, of the target and of the patch itself.
* BPS (``BPS1``): copy and read actions; CRC-32 of the source, of the target and of the patch itself.
* PPF 1.0, 2.0 and 3.0 (``PPF10``/``PPF20``/``PPF30``): the PlayStation patch format. PPF 2.0 records the input size and
  1,024 bytes of the image at 0x9320; PPF 3.0 records those bytes when the author asked for it (0x80A0 for a GI image).
  PPF 1.0, and a PPF 3.0 without them, are unchecked.
* VCDIFF (RFC 3284), as xdelta3 writes it: windows from the source or the target, the default code table and address
  cache, and xdelta3's Adler-32 of each target window when present. Secondary compression (xdelta3 ``-S``) and custom
  code tables are refused by name, never misread.

A mismatch is refused with what was expected and what the dump gives; a patch whose own checksum fails is called
damaged. A dump that already is the patch's target (UPS, BPS) is said so instead of being patched twice.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass


class PatchError(ValueError):
    """A patch that cannot be applied. ``key`` is the interface string (i18n), ``values`` its fields; ``str()`` is the
    English sentence the command line prints."""

    def __init__(self, key: str, message: str, **values):
        super().__init__(message)
        self.key = key
        self.values = values


@dataclass(frozen=True)
class Applied:
    """The patched bytes and how the dump was checked: ``check`` is 'crc32' (UPS, BPS: source and target),
    'adler32' (VCDIFF: each target window), 'block' (PPF: the recorded image block), or 'none' (IPS, PPF without a
    block, VCDIFF without checksums). ``detail`` is a short English description for the report."""
    data: bytes
    format: str
    check: str
    detail: str
    description: str = ''


def crc32(data) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def detect(patch: bytes) -> str | None:
    """The format of a patch from its first bytes, or None."""
    head = bytes(patch[:5])
    if head == b'PATCH':
        return 'ips'
    if head[:4] == b'UPS1':
        return 'ups'
    if head[:4] == b'BPS1':
        return 'bps'
    if head in (b'PPF10', b'PPF20', b'PPF30'):
        return 'ppf'
    if head[:4] == b'\xd6\xc3\xc4\x00':
        return 'vcdiff'
    return None


FORMAT_NAMES = {'ips': 'IPS', 'ups': 'UPS', 'bps': 'BPS', 'ppf': 'PPF', 'vcdiff': 'xdelta (VCDIFF)'}


def apply_patch(source, patch: bytes) -> Applied:
    """Apply any supported patch to `source` (bytes, bytearray or a memoryview)."""
    kind = detect(patch)
    if kind is None:
        raise PatchError('patch_unknown_format',
                         'This file is not a patch format Retro-Recomp reads (IPS, UPS, BPS, PPF or xdelta).')
    return APPLIERS[kind](source, patch)


def _truncated(name: str) -> PatchError:
    return PatchError('patch_damaged', f'The {name} patch is damaged: it ends in the middle of a record.', format=name)


def _mismatch(name: str, expected: str, found: str) -> PatchError:
    return PatchError('patch_source_mismatch',
                      f'This {name} patch was made for another dump: it expects {expected}, this dump gives {found}. '
                      'Use the exact version the patch names (region, revision, with or without a header).',
                      format=name, expected=expected, found=found)


# --- IPS -------------------------------------------------------------------------------------------------------------

def apply_ips(source, patch: bytes) -> Applied:
    out = bytearray(source)
    pos, end = 5, len(patch)
    while True:
        if pos + 3 > end:
            raise _truncated('IPS')
        if patch[pos:pos + 3] == b'EOF':
            pos += 3
            break
        offset = int.from_bytes(patch[pos:pos + 3], 'big')
        if pos + 5 > end:
            raise _truncated('IPS')
        size = int.from_bytes(patch[pos + 3:pos + 5], 'big')
        pos += 5
        if size:
            if pos + size > end:
                raise _truncated('IPS')
            chunk = patch[pos:pos + size]
            pos += size
        else:
            if pos + 3 > end:
                raise _truncated('IPS')
            size = int.from_bytes(patch[pos:pos + 2], 'big')
            chunk = bytes(patch[pos + 2:pos + 3]) * size
            pos += 3
        if offset + size > len(out):
            out.extend(bytes(offset + size - len(out)))
        out[offset:offset + size] = chunk
    if end - pos == 3:                            # the truncation extension: the target's length after EOF
        out = out[:int.from_bytes(patch[pos:pos + 3], 'big')]
    elif end != pos:
        raise PatchError('patch_damaged', 'The IPS patch is damaged: bytes follow its end marker.', format='IPS')
    return Applied(bytes(out), 'ips', 'none', 'IPS carries no checksum: the dump could not be checked')


# --- UPS and BPS: byuu's variable-length numbers -----------------------------------------------------------------

def _beat_number(patch: bytes, pos: int, name: str) -> tuple[int, int]:
    data, shift = 0, 1
    while True:
        if pos >= len(patch):
            raise _truncated(name)
        x = patch[pos]
        pos += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            return data, pos
        shift <<= 7
        data += shift


def _beat_footer(source, patch: bytes, name: str) -> tuple[int, int, int]:
    if len(patch) < 16:
        raise _truncated(name)
    end = len(patch)
    src_crc, dst_crc, own_crc = (int.from_bytes(patch[end - i:end - i + 4], 'little') for i in (12, 8, 4))
    if crc32(patch[:-4]) != own_crc:
        raise PatchError('patch_damaged', f'The {name} patch is damaged: its own checksum does not match.', format=name)
    found = crc32(source)
    if found != src_crc:
        if found == dst_crc:
            raise PatchError('patch_already_applied', f'This dump is already the patched game ({name} target CRC-32).',
                             format=name)
        raise _mismatch(name, f'CRC-32 {src_crc:08X}', f'{found:08X}')
    return src_crc, dst_crc, own_crc


def apply_ups(source, patch: bytes) -> Applied:
    src_crc, dst_crc, _ = _beat_footer(source, patch, 'UPS')
    pos = 4
    source_size, pos = _beat_number(patch, pos, 'UPS')
    target_size, pos = _beat_number(patch, pos, 'UPS')
    if source_size != len(source):
        raise _mismatch('UPS', f'{source_size} bytes', f'{len(source)} bytes')
    out = bytearray(source[:target_size])
    if len(out) < target_size:
        out.extend(bytes(target_size - len(out)))
    offset, end = 0, len(patch) - 12
    while pos < end:
        skip, pos = _beat_number(patch, pos, 'UPS')
        offset += skip
        while True:
            if pos >= end:
                raise _truncated('UPS')
            x = patch[pos]
            pos += 1
            if offset < target_size:
                out[offset] ^= x
            offset += 1
            if not x:
                break
    if crc32(out) != dst_crc:
        raise PatchError('patch_target_mismatch', 'The UPS patch gave a result whose CRC-32 is not the one it records.',
                         format='UPS')
    return Applied(bytes(out), 'ups', 'crc32', f'UPS: source CRC-32 {src_crc:08X} and target {dst_crc:08X} match')


def apply_bps(source, patch: bytes) -> Applied:
    src_crc, dst_crc, _ = _beat_footer(source, patch, 'BPS')
    pos = 4
    source_size, pos = _beat_number(patch, pos, 'BPS')
    target_size, pos = _beat_number(patch, pos, 'BPS')
    meta_size, pos = _beat_number(patch, pos, 'BPS')
    meta = bytes(patch[pos:pos + meta_size])
    pos += meta_size
    if source_size != len(source):
        raise _mismatch('BPS', f'{source_size} bytes', f'{len(source)} bytes')
    out = bytearray(target_size)
    out_off = src_rel = dst_rel = 0
    end = len(patch) - 12
    while pos < end:
        data, pos = _beat_number(patch, pos, 'BPS')
        command, length = data & 3, (data >> 2) + 1
        if out_off + length > target_size:
            raise PatchError('patch_damaged', 'The BPS patch is damaged: it writes past its target size.', format='BPS')
        if command == 0:                                      # SourceRead
            out[out_off:out_off + length] = source[out_off:out_off + length]
        elif command == 1:                                    # TargetRead
            if pos + length > end:
                raise _truncated('BPS')
            out[out_off:out_off + length] = patch[pos:pos + length]
            pos += length
        else:
            delta, pos = _beat_number(patch, pos, 'BPS')
            delta = -(delta >> 1) if delta & 1 else delta >> 1
            if command == 2:                                  # SourceCopy
                src_rel += delta
                if src_rel < 0 or src_rel + length > len(source):
                    raise PatchError('patch_damaged', 'The BPS patch is damaged: it copies outside the source.',
                                     format='BPS')
                out[out_off:out_off + length] = source[src_rel:src_rel + length]
                src_rel += length
            else:                                             # TargetCopy: may overlap what it writes
                dst_rel += delta
                if dst_rel < 0 or dst_rel >= out_off:
                    raise PatchError('patch_damaged', 'The BPS patch is damaged: it copies outside the target.',
                                     format='BPS')
                for i in range(length):
                    out[out_off + i] = out[dst_rel + i]
                dst_rel += length
        out_off += length
    if crc32(out) != dst_crc:
        raise PatchError('patch_target_mismatch', 'The BPS patch gave a result whose CRC-32 is not the one it records.',
                         format='BPS')
    return Applied(bytes(out), 'bps', 'crc32', f'BPS: source CRC-32 {src_crc:08X} and target {dst_crc:08X} match',
                   meta.decode('utf-8', 'replace'))


# --- PPF ---------------------------------------------------------------------------------------------------------------

PPF_BLOCK = {0: 0x9320, 1: 0x80A0}        # PPF 3.0 image types: BIN, GI (PPF 2.0 is always a BIN)


def _ppf_records_end(patch: bytes, size_bytes: int) -> int:
    """Where the records stop: before an attached FILE_ID.DIZ (marker, text, end marker, its length), else the end."""
    tail = len(patch) - size_bytes
    if tail >= 4 and patch[tail - 4:tail] == b'.DIZ':
        begin = patch.rfind(b'@BEGIN_FILE_ID.DIZ')
        if begin >= 0:
            return begin
    return len(patch)


def ppf_facts(patch: bytes) -> dict:
    """The header of a PPF patch: version, description, block check (offset, bytes) and where its records lie."""
    version = patch[3:5].decode('ascii')
    description = patch[6:56].decode('latin-1').rstrip(' \0')
    if version == '10':
        return dict(version=1, description=description, block=None, size=None, start=56, end=len(patch),
                    offset_bytes=4, undo=False)
    if version == '20':
        if len(patch) < 1084:
            raise _truncated('PPF')
        return dict(version=2, description=description, block=(PPF_BLOCK[0], bytes(patch[60:1084])),
                    size=int.from_bytes(patch[56:60], 'little'), start=1084, end=_ppf_records_end(patch, 4),
                    offset_bytes=4, undo=False)
    if len(patch) < 60:
        raise _truncated('PPF')
    image, has_block, undo = patch[56], patch[57], bool(patch[58])
    block = None
    if has_block:
        if len(patch) < 1084:
            raise _truncated('PPF')
        block = (PPF_BLOCK.get(image, PPF_BLOCK[0]), bytes(patch[60:1084]))
    return dict(version=3, description=description, block=block, size=None, start=1084 if has_block else 60,
                end=_ppf_records_end(patch, 2), offset_bytes=8, undo=undo)


def ppf_records(patch: bytes, facts: dict):
    """(offset, bytes) of each record of a PPF patch."""
    pos, end, width = facts['start'], facts['end'], facts['offset_bytes']
    while pos < end:
        if pos + width + 1 > end:
            raise _truncated('PPF')
        offset = int.from_bytes(patch[pos:pos + width], 'little')
        size = patch[pos + width]
        pos += width + 1
        if pos + size > end:
            raise _truncated('PPF')
        yield offset, bytes(patch[pos:pos + size])
        pos += size + (size if facts['undo'] else 0)


def ppf_check(read, length: int, facts: dict) -> str:
    """Check a dump against a PPF's header (``read(offset, size)`` gives its bytes): the check made, or PatchError."""
    if facts['size'] is not None and facts['size'] != length:
        raise _mismatch('PPF', f"{facts['size']} bytes", f'{length} bytes')
    if facts['block'] is None:
        return 'none'
    offset, block = facts['block']
    if read(offset, len(block)) != block:
        raise _mismatch('PPF', f'the image block at 0x{offset:X} it recorded', 'other bytes there')
    return 'block'


def apply_ppf(source, patch: bytes) -> Applied:
    facts = ppf_facts(patch)
    check = ppf_check(lambda offset, size: bytes(source[offset:offset + size]), len(source), facts)
    out = bytearray(source)
    for offset, chunk in ppf_records(patch, facts):
        if offset + len(chunk) > len(out):
            out.extend(bytes(offset + len(chunk) - len(out)))
        out[offset:offset + len(chunk)] = chunk
    detail = (f"PPF {facts['version']}.0: " +
              ('the image block it recorded matches' if check == 'block' else 'no image block recorded: the dump could not be checked'))
    return Applied(bytes(out), 'ppf', check, detail, facts['description'])


# --- VCDIFF (RFC 3284), as xdelta3 writes it ----------------------------------------------------------------------------

VCD_NOOP, VCD_ADD, VCD_RUN, VCD_COPY = 0, 1, 2, 3
_NEAR, _SAME = 4, 3


def _default_code_table() -> list:
    """RFC 3284 section 5.6: 256 entries of ((type, size, mode), (type, size, mode))."""
    noop = (VCD_NOOP, 0, 0)
    table = [((VCD_RUN, 0, 0), noop)]
    table += [((VCD_ADD, size, 0), noop) for size in range(0, 18)]
    for mode in range(9):
        table.append(((VCD_COPY, 0, mode), noop))
        table += [((VCD_COPY, size, mode), noop) for size in range(4, 19)]
    for mode in range(6):
        table += [((VCD_ADD, add, 0), (VCD_COPY, copy, mode)) for add in range(1, 5) for copy in range(4, 7)]
    for mode in range(6, 9):
        table += [((VCD_ADD, add, 0), (VCD_COPY, 4, mode)) for add in range(1, 5)]
    table += [((VCD_COPY, 4, mode), (VCD_ADD, 1, 0)) for mode in range(9)]
    assert len(table) == 256
    return table


_CODE_TABLE = _default_code_table()


def _vc_number(data, pos: int, end: int | None = None) -> tuple[int, int]:
    value, end = 0, len(data) if end is None else end
    while True:
        if pos >= end:
            raise _truncated('xdelta')
        x = data[pos]
        pos += 1
        value = (value << 7) | (x & 0x7F)
        if not x & 0x80:
            return value, pos


SECONDARY = {1: 'DJW', 2: 'LZMA', 16: 'FGK'}


def apply_vcdiff(source, patch: bytes) -> Applied:
    if len(patch) < 5:
        raise _truncated('xdelta')
    if patch[3] != 0:
        raise PatchError('patch_unsupported', f'This xdelta patch uses VCDIFF version {patch[3]}, which is not read.',
                         feature=f'VCDIFF version {patch[3]}')
    indicator, pos = patch[4], 5
    if indicator & 0x01:
        if pos >= len(patch):
            raise _truncated('xdelta')
        name = SECONDARY.get(patch[pos], f'#{patch[pos]}')
        raise PatchError('patch_unsupported',
                         f'This xdelta patch uses secondary compression ({name}), which Retro-Recomp does not read yet. '
                         'Make it again with xdelta3 -S none, or use a BPS patch.', feature=f'secondary compression {name}')
    if indicator & 0x02:
        raise PatchError('patch_unsupported', 'This xdelta patch uses a custom code table, which is not read.',
                         feature='custom code table')
    if indicator & 0x04:                                      # xdelta3's application header (file names): skipped
        size, pos = _vc_number(patch, pos)
        pos += size
    target = bytearray()
    checked = windows = 0
    while pos < len(patch):
        win, pos = patch[pos], pos + 1
        if win & 0x03 == 0x03:
            raise PatchError('patch_damaged', 'The xdelta patch is damaged: a window names two sources.', format='xdelta')
        seg_len = seg_pos = 0
        if win & 0x03:
            seg_len, pos = _vc_number(patch, pos)
            seg_pos, pos = _vc_number(patch, pos)
            base = source if win & 0x01 else target
            if seg_pos + seg_len > len(base):
                if win & 0x01:
                    raise _mismatch('xdelta', f'at least {seg_pos + seg_len} bytes', f'{len(base)} bytes')
                raise PatchError('patch_damaged', 'The xdelta patch is damaged: a window reads past its target.',
                                 format='xdelta')
            segment = bytes(base[seg_pos:seg_pos + seg_len])
        else:
            segment = b''
        _, pos = _vc_number(patch, pos)                       # length of the delta encoding
        window_len, pos = _vc_number(patch, pos)
        if pos >= len(patch):
            raise _truncated('xdelta')
        delta_indicator, pos = patch[pos], pos + 1
        if delta_indicator:
            raise PatchError('patch_unsupported',
                             'This xdelta patch compresses its sections (secondary compression), which Retro-Recomp '
                             'does not read yet. Make it again with xdelta3 -S none, or use a BPS patch.',
                             feature='secondary compression')
        data_len, pos = _vc_number(patch, pos)
        inst_len, pos = _vc_number(patch, pos)
        addr_len, pos = _vc_number(patch, pos)
        adler = None
        if win & 0x04:
            adler, pos = int.from_bytes(patch[pos:pos + 4], 'big'), pos + 4
        data_end = pos + data_len
        inst_pos, inst_end = data_end, data_end + inst_len
        addr_pos, addr_end = inst_end, inst_end + addr_len
        if addr_end > len(patch):
            raise _truncated('xdelta')
        data_pos = pos
        near, near_slot, same = [0] * _NEAR, 0, [0] * (_SAME * 256)
        out = bytearray()
        while inst_pos < inst_end:
            code, inst_pos = patch[inst_pos], inst_pos + 1
            for kind, size, mode in _CODE_TABLE[code]:
                if kind == VCD_NOOP:
                    continue
                if size == 0:
                    size, inst_pos = _vc_number(patch, inst_pos, inst_end)
                if kind == VCD_ADD:
                    if data_pos + size > data_end:
                        raise _truncated('xdelta')
                    out += patch[data_pos:data_pos + size]
                    data_pos += size
                elif kind == VCD_RUN:
                    if data_pos >= data_end:
                        raise _truncated('xdelta')
                    out += bytes(patch[data_pos:data_pos + 1]) * size
                    data_pos += 1
                else:
                    here = seg_len + len(out)
                    if mode == 0:
                        addr, addr_pos = _vc_number(patch, addr_pos, addr_end)
                    elif mode == 1:
                        value, addr_pos = _vc_number(patch, addr_pos, addr_end)
                        addr = here - value
                    elif mode < 2 + _NEAR:
                        value, addr_pos = _vc_number(patch, addr_pos, addr_end)
                        addr = near[mode - 2] + value
                    else:
                        if addr_pos >= addr_end:
                            raise _truncated('xdelta')
                        addr = same[(mode - 2 - _NEAR) * 256 + patch[addr_pos]]
                        addr_pos += 1
                    near[near_slot] = addr
                    near_slot = (near_slot + 1) % _NEAR
                    same[addr % (_SAME * 256)] = addr
                    if addr < 0 or addr >= here:
                        raise PatchError('patch_damaged', 'The xdelta patch is damaged: a copy reads ahead of itself.',
                                         format='xdelta')
                    if addr + size <= seg_len:
                        out += segment[addr:addr + size]
                    else:
                        for i in range(size):          # may overlap the bytes it writes
                            a = addr + i
                            out.append(segment[a] if a < seg_len else out[a - seg_len])
        if len(out) != window_len:
            raise PatchError('patch_damaged', 'The xdelta patch is damaged: a window has the wrong length.', format='xdelta')
        if adler is not None:
            checked += 1
            if zlib.adler32(out) & 0xFFFFFFFF != adler:
                raise _mismatch('xdelta', f'Adler-32 {adler:08X} for window {windows + 1}',
                                f'{zlib.adler32(out) & 0xFFFFFFFF:08X}')
        windows += 1
        target += out
        pos = addr_end
    if checked and checked == windows:
        return Applied(bytes(target), 'vcdiff', 'adler32',
                       f'xdelta: the Adler-32 of all {windows} target windows match')
    return Applied(bytes(target), 'vcdiff', 'none',
                   'xdelta without window checksums: the dump could not be checked')


APPLIERS = {'ips': apply_ips, 'ups': apply_ups, 'bps': apply_bps, 'ppf': apply_ppf, 'vcdiff': apply_vcdiff}
