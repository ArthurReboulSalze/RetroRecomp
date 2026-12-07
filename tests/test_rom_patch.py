"""Applying a player's patch to a copy of their dump (retrorecomp/rom_patch.py, rom_patch_formats.py).

Every format on authored data (no ROM byte, no third-party patch): each test builds its source, its patch and the target
it expects by hand. A patch made for another dump is refused with what it expected, a damaged patch is called damaged,
the original file is never changed, and the patched copy is a game of its own named « Title [hack] »."""
import hashlib
import json
import shutil
import tempfile
import unittest
import zlib
from pathlib import Path

from retrorecomp import rom_patch
from retrorecomp.batch import identify
from retrorecomp.rom_patch_formats import (PatchError, apply_bps, apply_ips, apply_patch, apply_ppf, apply_ups,
                                           apply_vcdiff, crc32, detect)

from tests.test_n64_profile import as_order, image as n64_image


# --- authored encoders -------------------------------------------------------------------------------------------------

def ips(records, truncate=None):
    out = bytearray(b'PATCH')
    for record in records:
        if record[0] == 'rle':
            _, offset, count, value = record
            out += offset.to_bytes(3, 'big') + b'\0\0' + count.to_bytes(2, 'big') + bytes([value])
        else:
            offset, data = record
            out += offset.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    out += b'EOF'
    if truncate is not None:
        out += truncate.to_bytes(3, 'big')
    return bytes(out)


def beat_number(value):
    out = bytearray()
    while True:
        x = value & 0x7F
        value >>= 7
        if not value:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        value -= 1


def beat_footer(body, source, target):
    body = bytes(body) + crc32(source).to_bytes(4, 'little') + crc32(target).to_bytes(4, 'little')
    return body + crc32(body).to_bytes(4, 'little')


def ups(source, target):
    body = bytearray(b'UPS1' + beat_number(len(source)) + beat_number(len(target)))
    size = len(target)
    src = bytes(source[:size]) + bytes(max(0, size - len(source)))
    last, i = 0, 0
    while i < size:
        if src[i] == target[i]:
            i += 1
            continue
        body += beat_number(i - last)
        while i < size and src[i] != target[i]:
            body.append(src[i] ^ target[i])
            i += 1
        body.append(0)
        i += 1
        last = i
    return beat_footer(body, source, target)


def bps(source, target, actions, metadata=b''):
    """actions: ('sread', n), ('tread', bytes), ('scopy', delta, n), ('tcopy', delta, n)."""
    body = bytearray(b'BPS1' + beat_number(len(source)) + beat_number(len(target)) + beat_number(len(metadata)) + metadata)
    for action in actions:
        if action[0] == 'sread':
            body += beat_number(((action[1] - 1) << 2) | 0)
        elif action[0] == 'tread':
            body += beat_number(((len(action[1]) - 1) << 2) | 1) + action[1]
        else:
            command = 2 if action[0] == 'scopy' else 3
            delta, length = action[1], action[2]
            body += beat_number(((length - 1) << 2) | command)
            body += beat_number((abs(delta) << 1) | (1 if delta < 0 else 0))
    return beat_footer(body, source, target)


def ppf(version, records, *, block=None, size=None, description=b'Authored test patch', undo=False, diz=None,
        image_type=0):
    out = bytearray(b'PPF%d0' % version + bytes([version - 1]) + description.ljust(50, b' ')[:50])
    if version == 2:
        out += size.to_bytes(4, 'little') + block
    elif version == 3:
        out += bytes([image_type, 1 if block is not None else 0, 1 if undo else 0, 0])
        if block is not None:
            out += block
    width = 8 if version == 3 else 4
    for offset, data in records:
        out += offset.to_bytes(width, 'little') + bytes([len(data)]) + data
        if undo:
            out += bytes(len(data))
    if diz is not None:
        out += b'@BEGIN_FILE_ID.DIZ' + diz + b'@END_FILE_ID.DIZ'
        out += len(diz).to_bytes(2 if version == 3 else 4, 'little')
    return bytes(out)


def vc_number(value):
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(out))


def vcdiff(windows, *, header=0, appheader=None):
    """windows: dicts with 'source' (None, ('source', pos, len) or ('target', pos, len)), 'ops' and 'adler' (bool).
    ops: ('add', bytes), ('run', byte, n), ('copy', addr, n, mode), ('add1copy4', byte, addr) (code 163: ADD 1 + COPY 4,
    mode 0). The encoder mirrors the RFC 3284 address cache, so every mode is written as a decoder must read it."""
    out = bytearray(b'\xd6\xc3\xc4\x00' + bytes([header | (0x04 if appheader is not None else 0)]))
    if appheader is not None:
        out += vc_number(len(appheader)) + appheader
    for window in windows:
        seg = window.get('source')
        seg_len = seg[2] if seg else 0
        data, inst, addr = bytearray(), bytearray(), bytearray()
        near, slot, same = [0] * 4, 0, [0] * 768
        produced = bytearray()

        def encode_address(target_addr, mode, here):
            nonlocal slot
            if mode == 0:
                addr.extend(vc_number(target_addr))
            elif mode == 1:
                addr.extend(vc_number(here - target_addr))
            elif mode < 6:
                assert target_addr >= near[mode - 2]
                addr.extend(vc_number(target_addr - near[mode - 2]))
            else:
                assert same[(mode - 6) * 256 + target_addr % 256] == target_addr and target_addr % 768 // 256 == mode - 6
                addr.append(target_addr % 256)
            near[slot] = target_addr
            slot = (slot + 1) % 4
            same[target_addr % 768] = target_addr

        for op in window['ops']:
            if op[0] == 'add':
                inst.append(1)
                inst.extend(vc_number(len(op[1])))
                data.extend(op[1])
                produced.extend(op[1])
            elif op[0] == 'run':
                inst.append(0)
                inst.extend(vc_number(op[2]))
                data.append(op[1])
                produced.extend(bytes([op[1]]) * op[2])
            elif op[0] == 'copy':
                _, target_addr, size, mode = op
                inst.append(19 + 16 * mode)
                inst.extend(vc_number(size))
                encode_address(target_addr, mode, seg_len + len(produced))
                produced.extend(b'?' * size)       # the length only: the test states the expected bytes itself
            else:                                  # ADD size 1 then COPY size 4, mode 0, in one code
                _, byte, target_addr = op
                inst.append(163)
                data.append(byte)
                produced.append(byte)
                encode_address(target_addr, 0, seg_len + len(produced))
                produced.extend(b'?' * 4)
        indicator = 0
        body = bytearray()
        if seg:
            indicator |= 0x01 if seg[0] == 'source' else 0x02
            body += vc_number(seg[2]) + vc_number(seg[1])
        if window.get('adler') is not None:
            indicator |= 0x04
        delta = bytearray(vc_number(len(produced)) + bytes([window.get('delta_indicator', 0)]))
        delta += vc_number(len(data)) + vc_number(len(inst)) + vc_number(len(addr))
        if window.get('adler') is not None:
            delta += window['adler'].to_bytes(4, 'big')
        delta += data + inst + addr
        out.append(indicator)
        out += body + vc_number(len(delta)) + delta
    return bytes(out)


def adler(data):
    return zlib.adler32(data) & 0xFFFFFFFF


SOURCE = bytes((i * 7 + 3) & 0xFF for i in range(1024))


class FormatTests(unittest.TestCase):
    def assertRefused(self, key, function, *args):
        with self.assertRaises(PatchError) as caught:
            function(*args)
        self.assertEqual(caught.exception.key, key, str(caught.exception))
        return caught.exception

    def test_detect_names_each_format_and_refuses_anything_else(self):
        self.assertEqual([detect(head) for head in (b'PATCH', b'UPS1x', b'BPS1x', b'PPF30', b'\xd6\xc3\xc4\x00\x00')],
                         ['ips', 'ups', 'bps', 'ppf', 'vcdiff'])
        self.assertRefused('patch_unknown_format', apply_patch, SOURCE, b'not a patch at all')

    def test_ips_records_rle_growth_and_truncation(self):
        patch = ips([(4, b'HACK'), ('rle', 100, 8, 0xEE), (1030, b'END')])
        result = apply_ips(SOURCE, patch)
        expected = bytearray(SOURCE)
        expected[4:8] = b'HACK'
        expected[100:108] = b'\xEE' * 8
        expected += bytes(1030 - 1024) + b'END'
        self.assertEqual(result.data, bytes(expected))
        self.assertEqual(result.check, 'none')
        self.assertEqual(apply_ips(SOURCE, ips([(0, b'X')], truncate=16)).data, b'X' + SOURCE[1:16])
        self.assertRefused('patch_damaged', apply_ips, SOURCE, ips([(4, b'HACK')])[:-4])
        self.assertRefused('patch_damaged', apply_ips, SOURCE, ips([(4, b'HACK')]) + b'JUNKJUNK')

    def test_ups_round_trip_checks_and_refusals(self):
        target = bytearray(SOURCE)
        target[10:14] = b'ABCD'
        target[500] ^= 0xFF
        target += b'GROWN'
        patch = ups(SOURCE, bytes(target))
        result = apply_ups(SOURCE, patch)
        self.assertEqual((result.data, result.check), (bytes(target), 'crc32'))
        other = bytearray(SOURCE)
        other[0] ^= 1
        error = self.assertRefused('patch_source_mismatch', apply_ups, bytes(other), patch)
        self.assertIn(f'{crc32(SOURCE):08X}', str(error))
        self.assertRefused('patch_already_applied', apply_ups, bytes(target), patch)
        broken = bytearray(patch)
        broken[6] ^= 0x40
        self.assertRefused('patch_damaged', apply_ups, SOURCE, bytes(broken))

    def test_ups_shrinking_target(self):
        target = SOURCE[:600]
        self.assertEqual(apply_ups(SOURCE, ups(SOURCE, target)).data, target)

    def test_bps_every_action_and_its_checks(self):
        tail = bytes(SOURCE[100:120])
        expected = SOURCE[:16] + b'HELLO' + tail + bytes([tail[-1]]) * 10 + SOURCE[16:20]
        # SourceRead copies the source at the output position; SourceCopy moves its own cursor; TargetCopy reads back what
        # was written (here from one byte behind: a run); the last SourceCopy goes back to 16 with a negative delta.
        actions = [('sread', 16), ('tread', b'HELLO'), ('scopy', 100, 20), ('tcopy', 40, 10), ('scopy', -104, 4)]
        patch = bps(SOURCE, expected, actions, metadata=b'<patch>test</patch>')
        result = apply_bps(SOURCE, patch)
        self.assertEqual((result.data, result.check, result.description), (expected, 'crc32', '<patch>test</patch>'))
        self.assertRefused('patch_source_mismatch', apply_bps, SOURCE[:-1] + b'\0', patch)
        self.assertRefused('patch_source_mismatch', apply_bps, SOURCE + b'\0', patch)
        self.assertRefused('patch_already_applied', apply_bps, expected, patch)
        self.assertRefused('patch_damaged', apply_bps, SOURCE, patch[:-1] + bytes([patch[-1] ^ 1]))

    def test_ppf_versions_blocks_undo_and_diz(self):
        source = bytes(0x9320 + 2048)
        source = source[:0x9320] + bytes(range(256)) * 8
        block = source[0x9320:0x9320 + 1024]
        records = [(16, b'PS1!'), (0x9400, b'\x01\x02')]
        expected = bytearray(source)
        expected[16:20] = b'PS1!'
        expected[0x9400:0x9402] = b'\x01\x02'
        for version, patch, check in (
                (1, ppf(1, records), 'none'),
                (2, ppf(2, records, block=block, size=len(source), diz=b'old style'), 'block'),
                (3, ppf(3, records, block=block, undo=True, diz=b'Made by someone'), 'block'),
                (3, ppf(3, records), 'none')):
            with self.subTest(version=version, check=check):
                result = apply_ppf(source, patch)
                self.assertEqual((result.data, result.check), (bytes(expected), check))
        other = bytearray(source)
        other[0x9320] ^= 1
        self.assertRefused('patch_source_mismatch', apply_ppf, bytes(other), ppf(3, records, block=block))
        self.assertRefused('patch_source_mismatch', apply_ppf, source + b'\0',
                           ppf(2, records, block=block, size=len(source)))
        self.assertRefused('patch_damaged', apply_ppf, source, ppf(3, records)[:-1])

    def test_vcdiff_modes_runs_windows_and_adler(self):
        window_one = (b'XY' + SOURCE[8:16] + b'Z' * 5 + SOURCE[8:12] + SOURCE[12:16] + b'XY' + b'XYXYXY' + b'!'
                      + SOURCE[20:24])
        ops = [('add', b'XY'),
               ('copy', 8, 8, 0),          # VCD_SELF: an absolute address in the source segment
               ('run', ord('Z'), 5),
               ('copy', 8, 4, 2),          # near slot 0 holds 8: offset 0
               ('copy', 12, 4, 3),         # near slot 1 holds 8: offset 4
               ('add', b'XY'),
               ('copy', 64 + 23, 6, 1),    # VCD_HERE, two bytes back: the copy overlaps what it writes (XYXYXY)
               ('add1copy4', ord('!'), 20)]
        windows = [{'source': ('source', 0, 64), 'ops': ops, 'adler': adler(window_one)},
                   {'source': ('target', 0, 4), 'ops': [('copy', 0, 4, 0), ('copy', 0, 4, 6)],
                    'adler': adler(window_one[:4] * 2)}]
        patch = vcdiff(windows, appheader=b'old//new/')
        result = apply_vcdiff(SOURCE, patch)
        self.assertEqual(result.data, window_one + window_one[:4] * 2)
        self.assertEqual(result.check, 'adler32')
        other = bytearray(SOURCE)
        other[9] ^= 1
        self.assertRefused('patch_source_mismatch', apply_vcdiff, bytes(other), patch)
        self.assertRefused('patch_source_mismatch', apply_vcdiff, SOURCE[:32], patch)
        unchecked = vcdiff([{'source': ('source', 0, 64), 'ops': ops}])
        self.assertEqual(apply_vcdiff(SOURCE, unchecked).check, 'none')

    def test_vcdiff_refuses_what_it_does_not_read_by_name(self):
        error = self.assertRefused('patch_unsupported', apply_vcdiff, SOURCE, vcdiff([], header=0x01) + b'\x01')
        self.assertIn('DJW', str(error))
        compressed = vcdiff([{'source': ('source', 0, 8), 'ops': [('copy', 0, 8, 0)], 'delta_indicator': 1}])
        self.assertRefused('patch_unsupported', apply_vcdiff, SOURCE, compressed)
        self.assertRefused('patch_unsupported', apply_vcdiff, SOURCE, vcdiff([], header=0x02))
        self.assertRefused('patch_damaged', apply_vcdiff, SOURCE,
                           vcdiff([{'source': ('source', 0, 8), 'ops': [('copy', 0, 8, 0)]}])[:-1])


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='rom-patch-test-'))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.store = self.folder / 'patched'

    def write(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def sms(self):
        data = bytearray(32768)
        data[0x100:0x110] = b'AUTHORED TEST !!'
        return self.write('Test Game (Europe).sms', bytes(data))

    def test_whole_file_copy_is_a_game_of_its_own_and_the_original_is_untouched(self):
        rom = self.sms()
        before = rom.read_bytes()
        target = bytearray(before)
        target[0x100:0x110] = b'PATCHED TEST !!!'
        patch = self.write('Test Game (Europe) [T-Fr].bps', bps(before, bytes(target), [('sread', 0x100),
                           ('tread', b'PATCHED TEST !!!'), ('scopy', 0x110, len(before) - 0x110)]))
        game = rom_patch.apply(rom, patch, directory=self.store)
        self.assertEqual(rom.read_bytes(), before)
        self.assertEqual(game.path.read_bytes(), bytes(target))
        self.assertEqual((game.title, game.hack, game.system), ('Test Game [T-Fr]', 'T-Fr', 'sms'))
        self.assertTrue(game.path.is_relative_to(self.store / 'sms'))
        item = identify(game.path)
        self.assertEqual((item.title, item.system, item.sha256), ('Test Game [T-Fr]', 'sms', game.sha256))
        # The original's « (Europe) » stays in the copy's name: the machine reads its region from it.
        self.assertEqual(game.path.name, 'Test Game [T-Fr] (Europe).sms')
        self.assertEqual(item.video_hint, identify(rom).video_hint)
        self.assertNotEqual(item.key, identify(rom).key)
        record = json.loads((game.path.parent / 'patch.json').read_text(encoding='utf-8'))
        self.assertEqual(record['original']['sha256'], hashlib.sha256(before).hexdigest())
        self.assertEqual(record['original']['crc32'], f'{zlib.crc32(before) & 0xFFFFFFFF:08X}')
        self.assertEqual((record['patch']['format'], record['patch']['check'], record['patch']['checked']),
                         ('bps', 'crc32', True))
        again = rom_patch.apply(rom, patch, directory=self.store)
        self.assertEqual((again.path, again.reused), (game.path, True))
        # A second hack on top of the first keeps the original's title.
        more = self.write('extra.ips', ips([(0x200, b'MORE')]))
        stacked = rom_patch.apply(game.path, more, name='Fix', directory=self.store)
        self.assertEqual(stacked.title, 'Test Game [T-Fr + Fix]')
        self.assertEqual(identify(stacked.path).title, 'Test Game [T-Fr + Fix]')

    def test_wrong_dump_is_refused_and_leaves_nothing(self):
        rom = self.sms()
        other = bytes(32768)
        patch = self.write('hack.ups', ups(other, other[:100] + b'X' + other[101:]))
        with self.assertRaises(PatchError) as caught:
            rom_patch.apply(rom, patch, directory=self.store)
        self.assertEqual(caught.exception.key, 'patch_source_mismatch')
        self.assertEqual([p for p in self.store.rglob('*') if p.is_file()], [])

    def test_unreadable_result_is_refused(self):
        rom = self.sms()
        patch = self.write('shrink.ips', ips([], truncate=10))
        with self.assertRaises(PatchError) as caught:
            rom_patch.apply(rom, patch, directory=self.store)
        self.assertEqual(caught.exception.key, 'patch_result_unreadable')
        self.assertEqual([p for p in self.store.rglob('*') if p.is_file()], [])

    def test_n64_patch_made_on_the_big_endian_image_applies_to_a_byte_swapped_dump(self):
        big = n64_image()
        swapped = self.write('Test 64 (USA).v64', as_order(big, 'v64'))
        target = bytearray(big)
        target[0x1000:0x1004] = b'16:9'
        patch = self.write('Test 64 - Widescreen.bps', bps(big, bytes(target), [('sread', 0x1000), ('tread', b'16:9'),
                           ('scopy', 0x1004, len(big) - 0x1004)]))
        game = rom_patch.apply(swapped, patch, directory=self.store)
        self.assertEqual(game.path.suffix, '.z64')
        self.assertEqual(game.path.read_bytes(), bytes(target))
        self.assertEqual((game.hack, game.record['patch']['applied_to']), ('Widescreen', 'machine_image'))
        self.assertEqual(identify(game.path).title, 'Test 64 [Widescreen]')

    def test_disc_patch_goes_on_its_own_track_and_the_others_follow(self):
        track1 = bytes(0x9320) + bytes(range(256)) * 8
        track2 = bytes([0xA5]) * 4096
        disc = self.folder / 'disc'
        disc.mkdir()
        (disc / 'Game (Track 1).bin').write_bytes(track1)
        (disc / 'Game (Track 2).bin').write_bytes(track2)
        cue = disc / 'Game.cue'
        cue.write_text('FILE "Game (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
                       'FILE "Game (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n', encoding='utf-8')
        self.assertEqual([p.name for p in rom_patch.cue_files(cue)], ['Game (Track 1).bin', 'Game (Track 2).bin'])
        staging = self.folder / 'staging'
        staging.mkdir()
        block_patch = ppf(3, [(8, b'WIDE')], block=track1[0x9320:0x9320 + 1024])
        applied, view, out, replaced = rom_patch._apply_to_disc(cue, block_patch, staging)
        self.assertEqual((applied.check, replaced), ('block', 'Game (Track 1).bin'))
        self.assertEqual(out.read_bytes()[:12], bytes(8) + b'WIDE')
        self.assertEqual((staging / 'Game (Track 2).bin').read_bytes(), track2)
        self.assertEqual((disc / 'Game (Track 1).bin').read_bytes(), track1)
        # A checked patch for the second track finds it.
        staging2 = self.folder / 'staging2'
        staging2.mkdir()
        second = bps(track2, b'B' + track2[1:], [('tread', b'B'), ('sread', len(track2) - 1)])
        applied, _, out, replaced = rom_patch._apply_to_disc(cue, second, staging2)
        self.assertEqual((replaced, out.read_bytes()[:2]), ('Game (Track 2).bin', b'B\xa5'))
        self.assertEqual((staging2 / 'Game (Track 1).bin').read_bytes(), track1)

    def test_unchecked_disc_patch_goes_on_the_first_data_track(self):
        disc = self.folder / 'cd'
        disc.mkdir()
        (disc / 'Track 01.bin').write_bytes(bytes([0x11]) * 4096)
        (disc / 'Track 02.bin').write_bytes(bytes([0x22]) * 4096)
        cue = disc / 'Game.cue'
        cue.write_text('FILE "Track 01.bin" BINARY\n  TRACK 01 AUDIO\n    INDEX 01 00:00:00\n'
                       'FILE "Track 02.bin" BINARY\n  TRACK 02 MODE1/2352\n    INDEX 01 00:00:00\n', encoding='utf-8')
        self.assertEqual([p.name for p in rom_patch.cue_files(cue, data_first=True)], ['Track 02.bin', 'Track 01.bin'])
        staging = self.folder / 'staging'
        staging.mkdir()
        applied, _, out, replaced = rom_patch._apply_to_disc(cue, ips([(0, b'PROG')]), staging)
        self.assertEqual((applied.check, replaced, out.read_bytes()[:5]), ('none', 'Track 02.bin', b'PROG"'))
        self.assertEqual((staging / 'Track 01.bin').read_bytes(), bytes([0x11]) * 4096)

    def test_patched_games_stay_out_of_the_shared_base_and_the_rewards(self):
        from unittest.mock import patch as mock
        from retrorecomp import online, shared_batch
        rom = self.sms()
        patch_file = self.write('fix.ips', ips([(0x100, b'X')]))
        with mock('retrorecomp.rom_patch.patches_directory', return_value=self.store):
            game = rom_patch.apply(rom, patch_file)
            key = f'sms:{game.sha256}'
            self.assertEqual(rom_patch.patched_identities(), frozenset({key}))
            original = identify(rom)
            self.assertEqual(shared_batch.rom_keys([('sms', original.sha256, rom), ('sms', game.sha256, game.path)]),
                             [f'sms:{original.sha256}'])
            with mock('retrorecomp.online_sharing.account', return_value={'token': 't'}), \
                    mock('retrorecomp.online_sharing.sending_available', return_value=True), \
                    mock('retrorecomp.online_sharing._save_converted') as saved:
                self.assertFalse(online.note_conversion('sms', game.sha256))
                saved.assert_not_called()
            with mock('retrorecomp.knowledge_exchange.pending_since_shared',
                      return_value=[key, f'sms:{original.sha256}']), \
                    mock('retrorecomp.online_sharing._restrict', side_effect=lambda collected, keys: keys), \
                    mock('retrorecomp.online_sharing._with_conversions', side_effect=lambda kept, collected: kept):
                self.assertEqual(online.pending({}), {f'sms:{original.sha256}'})

    def disk_set(self, count=3, size=4096, marker=None, absolute=True):
        folder = self.folder / 'disks'
        folder.mkdir(exist_ok=True)
        disks = []
        for number in range(1, count + 1):
            disk = folder / f'Saga (Japan)(Disk {number} of {count}).dim'
            disk.write_bytes(bytes([number]) * size)
            disks.append(disk)
        playlist = self.folder / 'Saga (Japan).m3u'
        lines = ['# generated'] + ([marker] if marker else []) + [str(disk) if absolute else f'disks/{disk.name}' for disk in disks]
        playlist.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return playlist, disks

    def test_each_patch_of_a_set_goes_on_the_disk_it_is_for(self):
        playlist, disks = self.disk_set(marker='# Retro-Recomp system: msx2plus', absolute=False)
        two = disks[1].read_bytes()
        three = disks[2].read_bytes()
        patches = [self.write('Saga EN (Disk 3).ips', ips([(0, b'THREE')])),
                   self.write('Saga EN disk2.bps', bps(two, b'TWO' + two[3:], [('tread', b'TWO'), ('sread', len(two) - 3)]))]
        staging = self.folder / 'staging'
        staging.mkdir()
        done, copy = rom_patch._apply_to_set(playlist, [(path, path.read_bytes()) for path in patches], staging, 'Saga [EN]')
        self.assertEqual([(name, disk, applied.check) for name, applied, disk, _ in done],
                         [('Saga EN (Disk 3).ips', disks[2].name, 'none'), ('Saga EN disk2.bps', disks[1].name, 'crc32')])
        self.assertEqual((staging / disks[2].name).read_bytes(), b'THREE' + three[5:])
        self.assertEqual((staging / disks[1].name).read_bytes()[:3], b'TWO')
        self.assertEqual((staging / disks[0].name).read_bytes(), disks[0].read_bytes())
        self.assertEqual(copy.read_text(encoding='utf-8').splitlines()[1:],
                         ['# Retro-Recomp system: msx2plus', *(disk.name for disk in disks)])
        self.assertEqual(rom_patch.playlist_entries(copy)[0], [staging / disk.name for disk in disks])
        self.assertEqual([disk.read_bytes()[:1] for disk in disks], [b'\x01', b'\x02', b'\x03'])   # originals untouched

    def test_a_checked_patch_finds_its_disk_whatever_its_name(self):
        playlist, disks = self.disk_set()
        one = disks[0].read_bytes()
        patch = self.write('fix.bps', bps(one, b'X' + one[1:], [('tread', b'X'), ('sread', len(one) - 1)]))
        staging = self.folder / 'staging'
        staging.mkdir()
        done, _ = rom_patch._apply_to_set(playlist, [(patch, patch.read_bytes())], staging, 'Saga [fix]')
        self.assertEqual(done[0][2], disks[0].name)

    def test_an_unchecked_patch_without_a_disk_number_is_refused(self):
        playlist, _ = self.disk_set()
        patch = self.write('translation.ips', ips([(0, b'X')]))
        staging = self.folder / 'staging'
        staging.mkdir()
        with self.assertRaises(PatchError) as caught:
            rom_patch._apply_to_set(playlist, [(patch, patch.read_bytes())], staging, 'Saga [x]')
        self.assertEqual(caught.exception.key, 'patch_set_ambiguous')

    def test_a_set_patched_through_apply_is_a_game_of_its_own(self):
        from types import SimpleNamespace
        from unittest.mock import patch as mock
        playlist, disks = self.disk_set()
        patches = [self.write(f'Saga (Japan) [T-En] (Disk {n}).ips', ips([(0, b'EN%d' % n)])) for n in (1, 2)]

        def identify(path, system=None):
            return SimpleNamespace(error='', system='x68', title='Saga', sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())
        with mock('retrorecomp.rom_patch._identify', side_effect=identify):
            game = rom_patch.apply(playlist, patches, directory=self.store)
            again = rom_patch.apply(playlist, list(reversed(patches)), directory=self.store)
        self.assertEqual((game.title, game.path.suffix), ('Saga [T-En]', '.m3u'))
        self.assertEqual([entry['disk'] for entry in game.record['patches']], [disks[0].name, disks[1].name])
        self.assertFalse(game.record['patch']['checked'])
        self.assertEqual(rom_patch.playlist_entries(game.path)[0][0].read_bytes()[:3], b'EN1')
        self.assertEqual(again.path, game.path)                 # the same disks: the same copy, whatever the order given
        with self.assertRaises(PatchError) as caught:
            rom_patch.apply(self.sms(), patches)
        self.assertEqual(caught.exception.key, 'patch_one_file')

    def test_an_ips_goes_on_the_machine_image_where_the_machine_says_so(self):
        from tests.test_registration_surface import snes_rom
        # SNES: the IPS's offsets are those of the image without the copier header.
        headered = self.write('Synth (USA).smc', snes_rom(copier=True))
        patch_file = self.write('Synth - Fix.ips', ips([(0x10, b'FIX')]))
        game = rom_patch.apply(headered, patch_file, directory=self.store)
        expected = bytearray(snes_rom())
        expected[0x10:0x13] = b'FIX'
        self.assertEqual((game.path.suffix, game.path.read_bytes()), ('.sfc', bytes(expected)))
        self.assertEqual((game.record['patch']['applied_to'], game.record['patch']['applied_form']), ('machine_image', 'header'))
        # N64: an IPS made on the big-endian image, given a byte-swapped dump.
        big = n64_image()
        swapped = self.write('Test 64 (USA).v64', as_order(big, 'v64'))
        game = rom_patch.apply(swapped, self.write('Test 64 - Fix.ips', ips([(0x1000, b'WIDE')])), directory=self.store)
        self.assertEqual(game.path.read_bytes()[0x1000:0x1004], b'WIDE')
        self.assertEqual((game.path.suffix, game.record['patch']['applied_form']), ('.z64', 'order'))
        # A machine that declares nothing keeps the file as the player has it (the NES patches its headered file).
        from retrorecomp.systems import get_profile
        self.assertIsNone(get_profile('nes').rom_patching)
        self.assertEqual(rom_patch.target_for(get_profile('snes'), headered), ('file', ''))

    def test_image_form_tells_the_files_own_bytes_from_other_bytes(self):
        import random
        import time
        rng = random.Random(4)
        body = bytes(rng.randrange(256) for _ in range(64 * 1024))
        swapped = bytearray(body)
        swapped[0::2], swapped[1::2] = body[1::2], body[0::2]
        self.assertEqual(rom_patch.image_form(bytes(swapped), body), 'order')            # a 16-bit byte swap
        self.assertEqual(rom_patch.image_form(rom_patch._swap32(body), body), 'order')   # a 32-bit byte swap
        self.assertEqual(rom_patch.image_form(bytes(512) + body, body), 'header')        # a leading copier header
        smd = bytearray(512)
        for offset in range(0, len(body), 16384):                                         # .smd: 8 KiB odd bytes, 8 KiB even
            block = body[offset:offset + 16384]
            smd += block[1::2] + block[0::2]
        self.assertEqual(rom_patch.image_form(bytes(smd), body), 'header_order')
        decoded = bytes(int(f'{value:08b}'[::-1], 2) for value in body)                  # same length, other bytes
        self.assertEqual(rom_patch.image_form(decoded, body), '')
        self.assertEqual(rom_patch.image_form(body[:1000], body), '')                    # a larger image (decompressed)
        self.assertEqual(rom_patch.image_form(bytes(100) + body, body[:-100]), '')       # neither a header nor a reordering
        self.assertEqual(rom_patch.image_form(body, body), '')
        big = bytes(64 * 1024 * 1024)
        started = time.perf_counter()
        self.assertEqual(rom_patch.image_form(big[:-1] + b'\x01', big[:-2] + b'\x01\x00'), 'order')
        self.assertLess(time.perf_counter() - started, 0.5)                               # sampled blocks, not the whole dump
        self.assertTrue(rom_patch.checks_nothing(ips([(0, b'X')])))
        self.assertFalse(rom_patch.checks_nothing(bps(b'ab', b'ac', [('sread', 1), ('tread', b'c')])))

    def test_a_pc_engine_card_with_a_copier_header_takes_patches_made_without_it(self):
        from tests.test_pc_engine import card
        plain = card(32)                                       # 256 KiB, the No-Intro form patch authors use
        headered = self.write('Card Game (Japan).pce', bytes(512) + plain)
        # An IPS goes on the image without the header (the HuCard's own image, pce_rom.HuCard.data).
        game = rom_patch.apply(headered, self.write('Card Game - Fix.ips', ips([(0x10, b'FIX')])), directory=self.store)
        self.assertEqual(game.path.read_bytes(), plain[:0x10] + b'FIX' + plain[0x13:])
        self.assertEqual((game.path.suffix, game.record['patch']['applied_form']), ('.pce', 'header'))
        # A BPS made on the plain card fails on the headered file, then matches the image.
        target = b'T' + plain[1:]
        game = rom_patch.apply(headered, self.write('Card Game - T.bps', bps(plain, target, [('tread', b'T'), ('sread', len(plain) - 1)])),
                               directory=self.store)
        self.assertEqual((game.path.read_bytes(), game.record['patch']['checked']), (target, True))

    def test_an_old_ips_made_on_the_headered_file_can_go_on_the_file(self):
        import zipfile
        from tests.test_registration_surface import snes_rom
        headered = self.write('Synth (USA).smc', snes_rom(copier=True))
        plain = self.write('Plain (USA).sfc', snes_rom())
        self.assertTrue(rom_patch.has_copier_header(headered))
        self.assertFalse(rom_patch.has_copier_header(plain))
        archive = self.folder / 'Zipped (USA).zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('Zipped (USA).smc', snes_rom(copier=True))
        self.assertTrue(rom_patch.has_copier_header(archive))
        # The same IPS, made on the headered file: offset 0x210 is 0x10 of the image.
        patch_file = self.write('Synth - Old fix.ips', ips([(0x210, b'OLD')]))
        game = rom_patch.apply(headered, patch_file, on_file=True, directory=self.store)
        expected = bytearray(snes_rom(copier=True))
        expected[0x210:0x213] = b'OLD'
        self.assertEqual((game.path.read_bytes(), game.path.suffix), (bytes(expected), '.smc'))
        self.assertEqual(game.record['patch']['applied_to'], 'file')

    def arcade_set(self):
        import zipfile
        archive = self.folder / 'brawl.zip'
        members = {'br_36.11f': bytes([0x11]) * 4096, 'br_42.11h': bytes([0x22]) * 4096, 'br-5m.7a': bytes([0x33]) * 4096}
        with zipfile.ZipFile(archive, 'w') as out:
            for name, data in members.items():
                out.writestr(name, data)
        return archive, members

    def test_each_patch_of_a_romset_goes_on_the_member_it_is_for(self):
        import zipfile
        archive, members = self.arcade_set()
        before = archive.read_bytes()
        program = members['br_42.11h']
        patches = [self.write('br_36.11f.ips', ips([(0, b'AE')])),
                   self.write('anniversary.bps', bps(program, b'NEW' + program[3:], [('tread', b'NEW'), ('sread', len(program) - 3)]))]
        staging = self.folder / 'staging'
        staging.mkdir()

        seen = []

        class Profile:                      # a machine whose reader picks the set inside a ZIP by the ZIP's name
            @staticmethod
            def patched_set_name(path, found):
                seen.append((path, found))
                return 'brawlae'
        done, copy = rom_patch._apply_to_romset(archive, [(path, path.read_bytes()) for path in patches], staging, 'Brawl [AE]', Profile())
        self.assertEqual([(name, member, applied.check) for name, applied, member, _ in done],
                         [('br_36.11f.ips', 'br_36.11f', 'none'), ('anniversary.bps', 'br_42.11h', 'crc32')])
        self.assertEqual(copy.name, 'brawlae.zip')
        self.assertEqual(seen[0][0], archive)
        self.assertEqual([(name, size) for name, crc, size in seen[0][1]], [(name, 4096) for name in members])
        with zipfile.ZipFile(copy) as made:
            self.assertEqual(made.namelist(), ['br_36.11f', 'br_42.11h', 'br-5m.7a'])
            self.assertEqual(made.read('br_36.11f')[:3], b'AE\x11')
            self.assertEqual(made.read('br_42.11h')[:3], b'NEW')
            self.assertEqual(made.read('br-5m.7a'), members['br-5m.7a'])

        class Unknown:                      # no catalogued set: refused, never guessed
            @staticmethod
            def patched_set_name(path, found):
                return None
        staging2 = self.folder / 'staging2'
        staging2.mkdir()
        with self.assertRaises(PatchError) as caught:
            rom_patch._apply_to_romset(archive, [(patches[0], patches[0].read_bytes())], staging2, 'Brawl [x]', Unknown())
        self.assertEqual(caught.exception.key, 'patch_result_unreadable')
        self.assertEqual(archive.read_bytes(), before)
        unnamed = self.write('fix.ips', ips([(0, b'X')]))
        with self.assertRaises(PatchError) as caught:
            rom_patch._apply_to_romset(archive, [(unnamed, unnamed.read_bytes())], staging, 'Brawl [x]', Profile())
        self.assertEqual(caught.exception.key, 'patch_member_ambiguous')

    def test_a_romset_patched_through_apply_is_a_game_of_its_own(self):
        from types import SimpleNamespace
        from unittest.mock import patch as mock
        archive, _ = self.arcade_set()
        patches = [self.write('br_36.11f.ips', ips([(0, b'AE')])), self.write('br_42.11h.ips', ips([(0, b'AE')]))]

        def identify(path, system=None):
            return SimpleNamespace(error='', system='cps1', title='Brawl', sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())
        with mock('retrorecomp.rom_patch._identify', side_effect=identify):
            game = rom_patch.apply(archive, patches, name='AE', directory=self.store)
            again = rom_patch.apply(archive, list(reversed(patches)), name='AE', directory=self.store)
        self.assertEqual((game.title, game.path.suffix, game.system), ('Brawl [AE]', '.zip', 'cps1'))
        self.assertEqual([entry['member'] for entry in game.record['patches']], ['br_36.11f', 'br_42.11h'])
        self.assertEqual(again.path, game.path)

    def test_media_not_patchable_yet_say_why(self):
        from retrorecomp.systems import get_profile
        sms, cps1, ng = get_profile('sms'), get_profile('cps1'), get_profile('ng')
        for profile, name, words in ((sms, 'game.lha', 'WHDLoad'),
                                     (sms, 'disc.chd', 'CHD'),
                                     (sms, 'disk.ipf', 'flux'), (sms, 'disk.STX', 'flux'), (sms, 'disk.msa', '.st')):
            with self.subTest(name=name, machine=profile.id):
                target, reason = rom_patch.target_for(profile, self.folder / name)
                self.assertEqual(target, '')
                self.assertIn(words, reason)
        self.assertEqual(rom_patch.target_for(sms, self.folder / 'game.zip'), ('archived_file', ''))
        self.assertEqual(rom_patch.target_for(cps1, self.folder / 'set.zip'), ('romset', ''))
        self.assertEqual(rom_patch.target_for(ng, self.folder / 'set.zip'), ('romset', ''))
        self.assertEqual(rom_patch.target_for(sms, self.folder / 'game.cue'), ('disc_track', ''))
        self.assertEqual(rom_patch.target_for(sms, self.folder / 'disks.m3u'), ('disk_set', ''))
        self.assertEqual(rom_patch.target_for(sms, self.folder)[0], '')

    def test_a_cartridge_in_a_zip_is_patched_and_the_copy_is_unzipped(self):
        import zipfile
        data = bytearray(32768)
        data[0x100:0x110] = b'AUTHORED TEST !!'
        archive = self.folder / 'Zipped Game (Japan).zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('Zipped Game (Japan).sms', bytes(data))
        before = archive.read_bytes()
        target = bytes(data[:0x100]) + b'ENGLISH' + bytes(data[0x107:])
        patch_file = self.write('Zipped Game (Japan) [T-En].bps',
                                bps(bytes(data), target, [('sread', 0x100), ('tread', b'ENGLISH'), ('scopy', 0x107, len(data) - 0x107)]))
        game = rom_patch.apply(archive, patch_file, directory=self.store)
        self.assertEqual((game.path.suffix, game.path.read_bytes(), game.title), ('.sms', target, 'Zipped Game [T-En]'))
        self.assertEqual(archive.read_bytes(), before)
        self.assertEqual(identify(game.path).title, 'Zipped Game [T-En]')

    def game_gear(self):
        data = bytearray(32768)
        data[0x100:0x110] = b'AUTHORED GG TEST'
        data[0x7ff0:0x7ff8] = b'TMR SEGA'
        data[0x7fff] = 0x70                                   # region 7: a Game Gear cartridge
        return self.write('Pocket Game (World).gg', bytes(data))

    def test_a_patch_can_make_the_game_another_machines_with_the_same_processor(self):
        rom = self.game_gear()
        before = rom.read_bytes()
        self.assertEqual(identify(rom).system, 'gg')
        # As a GG2SMS hack does: the header says Master System (region 4) and the game draws the full screen.
        patch_file = self.write('PocketGame-GG-GG2SMS-1.0.ips', ips([(0x7fff, bytes([0x4C])), (0x100, b'FULL SCREEN')]))
        self.assertEqual(rom_patch.suggested_system(patch_file, 'gg'), 'sms')
        game = rom_patch.apply(rom, patch_file, result_system='sms', directory=self.store)
        self.assertEqual((game.system, game.path.suffix), ('sms', '.sms'))
        self.assertTrue(game.path.is_relative_to(self.store / 'sms'))
        item = identify(game.path)
        self.assertEqual((item.system, item.title), ('sms', game.title))
        self.assertEqual((game.record['system'], game.record['original']['system'], game.record['original']['sha256']),
                         ('sms', 'gg', hashlib.sha256(before).hexdigest()))
        self.assertEqual(rom.read_bytes(), before)

    def test_a_machine_with_another_processor_is_refused(self):
        rom = self.game_gear()
        patch_file = self.write('x.ips', ips([(0x100, b'X')]))
        with self.assertRaises(PatchError) as caught:
            rom_patch.apply(rom, patch_file, result_system='nes', directory=self.store)
        self.assertEqual(caught.exception.key, 'patch_machine_refused')
        self.assertIn('sms', str(caught.exception))

    def test_the_suggestion_reads_names_and_readmes_and_only_allowed_machines(self):
        folder = self.folder / 'Hack-1.5'
        folder.mkdir()
        plain = folder / 'hack.ips'
        plain.write_bytes(ips([]))
        self.assertIsNone(rom_patch.suggested_system(plain, 'gg'))
        (folder / 'readme.txt').write_text('A Game Gear to Master System conversion (GG to SMS).', encoding='utf-8')
        self.assertEqual(rom_patch.suggested_system(plain, 'gg'), 'sms')
        self.assertIsNone(rom_patch.suggested_system(plain, 'nes'))     # an NES game never becomes a Master System one
        self.assertIn('gbc', [profile.id for profile in rom_patch.other_machines('gb')])
        self.assertNotIn('nes', [profile.id for profile in rom_patch.other_machines('gg')])
        # A family is the same main CPU and the same host-kit adapter: not every Z80 or 68000 machine.
        self.assertEqual([profile.id for profile in rom_patch.other_machines('gg')], ['sms'])
        self.assertEqual([profile.id for profile in rom_patch.other_machines('gb')], ['gbc'])
        self.assertNotIn('atarist', [profile.id for profile in rom_patch.other_machines('md')])

    def test_hack_names_from_patch_file_names(self):
        for stem, title, expected in (('Super Game (USA) [T-Fr]', 'Super Game', 'T-Fr'),
                                      ('Super Game - Widescreen', 'Super Game', 'Widescreen'),
                                      ('widescreen_v1.2', 'Super Game', 'widescreen_v1.2'),
                                      ('Super Game (USA)', 'Super Game', 'Super Game (USA)'),
                                      ('Ristar the Shooting Star 1.5 GG2SMS', 'Ristar - The Shooting Star', '1.5 GG2SMS')):
            with self.subTest(stem=stem):
                self.assertEqual(rom_patch.hack_name(Path(stem + '.bps'), title), expected)


class WindowHandlerTests(unittest.TestCase):
    """The right-click's end (gui_queue.patch_finished) on a stand-in for the window: the copy joins the list and is
    selected; a refusal is said in the player's language. No Tk window is made."""

    def window(self):
        import queue
        from types import SimpleNamespace
        from retrorecomp.i18n import tr
        added, selected = [], []
        stub = SimpleNamespace(messages=queue.Queue(), items={}, tr=lambda key, **values: tr(key, 'fr', **values),
                               busy=False, updating=False, patching=True, app=None)
        stub.add_paths = lambda paths: added.extend(paths) or stub.items.update({'row9': SimpleNamespace(path=paths[0])})
        stub.table = SimpleNamespace(selection_set=selected.append, see=lambda row: None)
        return stub, added, selected

    def test_success_queues_and_selects_the_copy(self):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        stub, added, selected = self.window()
        path = Path(tempfile.gettempdir()).resolve() / 'Game [Hack].sms'
        game = SimpleNamespace(path=path, title='Game [Hack]', record={'patch': {'checked': False}})
        QueueMixin.patch_finished(stub, {'game': game})
        self.assertEqual((added, selected, stub.patching), ([path], ['row9'], False))
        line = stub.messages.get_nowait()[1]
        self.assertIn('Game [Hack]', line)
        self.assertIn('ne vérifie rien', line)

    def test_refusal_is_translated(self):
        from unittest.mock import patch
        from retrorecomp.gui_queue import QueueMixin
        stub, added, _ = self.window()
        error = PatchError('patch_source_mismatch', 'English', format='BPS', expected='CRC-32 1234ABCD', found='00000000')
        with patch('retrorecomp.gui_queue.messagebox.showwarning') as shown:
            QueueMixin.patch_finished(stub, {'error': error})
        self.assertEqual(added, [])
        self.assertIn('CRC-32 1234ABCD attendu', shown.call_args[0][1])


    def test_the_log_says_which_form_got_the_patch(self):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        stub, _, _ = self.window()
        game = SimpleNamespace(path=Path('Game [Fix].sfc'), title='Game [Fix]',
                               record={'patch': {'checked': False, 'applied_to': 'machine_image', 'applied_form': 'header'},
                                       'original': {'crc32': '1234ABCD'}})
        QueueMixin.patch_finished(stub, {'game': game})
        line = stub.messages.get_nowait()[1]
        self.assertIn('sans son en-tête de copieur (CRC32 1234ABCD)', line)
        self.assertNotIn('compare-le', line)

    def test_a_conversion_started_meanwhile_keeps_its_queue(self):
        from types import SimpleNamespace
        from retrorecomp.gui_queue import QueueMixin
        stub, added, selected = self.window()
        stub.busy = True
        game = SimpleNamespace(path=Path('Game [Hack].sms'), title='Game [Hack]', record={'patch': {'checked': True}})
        QueueMixin.patch_finished(stub, {'game': game})
        self.assertEqual((added, selected, stub.patching), ([], [], False))
        self.assertIn('une conversion a démarré', stub.messages.get_nowait()[1])

    def test_one_patch_at_a_time(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from retrorecomp.gui_queue import QueueMixin
        stub, _, _ = self.window()
        stub.items['row1'] = SimpleNamespace(path=Path('Game.sms'), system='sms', title='Game')
        with patch('retrorecomp.gui_queue.filedialog.askopenfilenames') as asked:
            QueueMixin.apply_patch_to(stub, 'row1')          # the first patch is still running (patching)
            stub.patching, stub.busy = False, True
            QueueMixin.apply_patch_to(stub, 'row1')          # a conversion is running
        asked.assert_not_called()


    def test_the_window_asks_before_converting_as_another_machine(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from retrorecomp.gui_queue import QueueMixin
        for answer, expected in ((True, 'sms'), (False, None)):
            with self.subTest(answer=answer):
                stub, _, _ = self.window()
                stub.patching = False
                stub.app = SimpleNamespace(winfo_exists=lambda: True, after=lambda ms, call: (time.sleep(0.01), call()))
                stub.patch_finished = lambda outcome: None
                stub.items['row1'] = SimpleNamespace(path=Path('Pocket Game.gg'), system='gg', title='Pocket Game')
                with patch('retrorecomp.gui_queue.filedialog.askopenfilenames', return_value=('Pocket-GG2SMS-1.5.ips',)), \
                        patch('retrorecomp.gui_queue.messagebox.askyesno', return_value=answer) as asked, \
                        patch('retrorecomp.gui_queue.rom_patch.apply') as applied:
                    QueueMixin.apply_patch_to(stub, 'row1')
                self.assertIn('Master System', asked.call_args[0][1])
                self.assertEqual(applied.call_args.kwargs['result_system'], expected)


    def test_the_explicit_entry_asks_nothing_and_keeps_its_machine(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from retrorecomp.gui_queue import QueueMixin
        stub, _, _ = self.window()
        stub.patching = False
        stub.app = SimpleNamespace(winfo_exists=lambda: True, after=lambda ms, call: call())
        stub.patch_finished = lambda outcome: None
        stub.items['row1'] = SimpleNamespace(path=Path('Pocket Game.gb'), system='gb', title='Pocket Game')
        with patch('retrorecomp.gui_queue.filedialog.askopenfilenames', return_value=('Pocket Game DX.bps',)), \
                patch('retrorecomp.gui_queue.messagebox.askyesno') as asked, \
                patch('retrorecomp.gui_queue.rom_patch.apply') as applied:
            QueueMixin.apply_patch_to(stub, 'row1', result_system='gbc')
        asked.assert_not_called()
        self.assertEqual(applied.call_args.kwargs['result_system'], 'gbc')


    def test_the_file_entry_reaches_apply(self):
        from types import SimpleNamespace
        import time
        from unittest.mock import patch
        from retrorecomp.gui_queue import QueueMixin
        stub, _, _ = self.window()
        stub.patching = False
        # after() waits its delay, as Tk's does: called at once, the poll called itself until the patch thread ended, past the
        # recursion limit when the thread was slow to run (every core busy).
        stub.app = SimpleNamespace(winfo_exists=lambda: True, after=lambda ms, call: (time.sleep(ms / 1000), call()))
        stub.patch_finished = lambda outcome: None
        stub.items['row1'] = SimpleNamespace(path=Path('Synth (USA).smc'), system='snes', title='Synth')
        with patch('retrorecomp.gui_queue.filedialog.askopenfilenames', return_value=('old.ips',)), \
                patch('retrorecomp.gui_queue.rom_patch.apply') as applied:
            QueueMixin.apply_patch_to(stub, 'row1', on_file=True)
        self.assertTrue(applied.call_args.kwargs['on_file'])


class CommandLineTests(unittest.TestCase):
    """`convert ROM --patch FILE`: the same entry as the window's right-click, then the ordinary conversion of the copy."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='rom-patch-cli-'))
        self.addCleanup(shutil.rmtree, self.folder, True)
        data = bytearray(32768)
        data[0x100:0x110] = b'AUTHORED TEST !!'
        self.rom = self.folder / 'Test Game (Europe).sms'
        self.rom.write_bytes(bytes(data))

    def run_convert(self, *extra):
        from unittest.mock import patch
        from tests.test_cli import run
        seen = []

        def convert(items, output, **options):
            seen.extend(items)
            return {'games': [{'status': 'success', 'executable': str(self.folder / 'out' / 'game.exe')}]}
        with patch('RetroRecomp.convert_batch', side_effect=convert):
            code, _, err = run('convert', self.rom, '--output', self.folder / 'out', '--language', 'en', *extra)
        return code, err, seen

    def test_convert_with_a_patch_converts_the_patched_copy(self):
        before = self.rom.read_bytes()
        patch_file = self.folder / 'Test Game [Translation].ips'
        patch_file.write_bytes(ips([(0x100, b'PATCHED')]))
        code, err, seen = self.run_convert('--patch', patch_file)
        self.assertEqual(code, 0, err)
        self.assertEqual([(item.title, item.system) for item in seen], [('Test Game [Translation]', 'sms')])
        self.assertEqual(seen[0].path.read_bytes()[0x100:0x107], b'PATCHED')
        self.assertEqual(self.rom.read_bytes(), before)
        self.assertIn('IPS carries no checksum', err)
        self.assertIn(f"your dump's CRC32 is {zlib.crc32(before) & 0xFFFFFFFF:08X}", err)
        code, err, seen = self.run_convert('--patch', patch_file, '--patch-name', 'FR')
        self.assertEqual([item.title for item in seen], ['Test Game [FR]'])

    def test_patch_system_converts_the_copy_as_the_other_machines_game(self):
        data = bytearray(32768)
        data[0x7ff0:0x7ff8] = b'TMR SEGA'
        data[0x7fff] = 0x70
        self.rom = self.folder / 'Pocket Game (World).gg'
        self.rom.write_bytes(bytes(data))
        patch_file = self.folder / 'Pocket Game GG2SMS.ips'
        patch_file.write_bytes(ips([(0x7fff, bytes([0x4C]))]))
        code, err, seen = self.run_convert('--patch', patch_file, '--patch-system', 'sms')
        self.assertEqual(code, 0, err)
        self.assertEqual([(item.system, item.path.suffix) for item in seen], [('sms', '.sms')])
        code, err, seen = self.run_convert('--patch-system', 'sms')
        self.assertNotEqual(code, 0)
        self.assertIn('go with --patch', err)

    def test_a_patch_for_another_dump_is_refused_before_any_conversion(self):
        from retrorecomp import cli_support
        other = bytes(32768)
        patch_file = self.folder / 'hack.bps'
        patch_file.write_bytes(bps(other, b'X' + other[1:], [('tread', b'X'), ('sread', len(other) - 1)]))
        code, err, seen = self.run_convert('--patch', patch_file)
        self.assertEqual((code, seen), (cli_support.REFUSED, []))
        self.assertIn('made for another dump', err)


if __name__ == '__main__':
    unittest.main()
