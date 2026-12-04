"""Authored interrupt/WAI fixtures exercising the real SNES frame scheduler."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import supernintendo
from retrorecomp.snes_rom import read_snes_rom
from retrorecomp.console16 import prepare16, probe16, reference_differences
from retrorecomp.library import atomic_json


def cartridge(handler, pal=False, irq=False):
    rom = bytearray([0xea] * 0x8000)
    # Native mode, 8-bit registers, stack in WRAM, enable NMI, WAI/BRA.
    reset = bytes.fromhex('78 18 fb c2 30 a2 ff 1f 9a e2 30 ad 3f 21 29 10 c9')
    # Read the real $213F bus register. A wrong region bit hangs the guest;
    # reference/native agreement alone would not prove the expected value.
    reset += bytes((0x10 if pal else 0,)) + bytes.fromhex('d0 fe a9 80 8d 00 21')
    reset += bytes.fromhex('a9 2c 8d 09 42 a9 01 8d 0a 42 a9 20 8d 00 42 58' if irq else
                           'a9 81 8d 00 42')
    reset += bytes.fromhex('cb 80 fd')
    rom[:len(reset)] = reset
    rom[0x100:0x100 + len(handler)] = handler
    rom[0x7fc0:0x7fd5] = b'RR SCHEDULER FIXTURE'.ljust(21, b' ')
    rom[0x7fd5:0x7fdc] = bytes((0x20, 0, 5, 0, 2 if pal else 1, 0, 0))
    rom[0x7fdc:0x7fe0] = bytes.fromhex('cb ed 34 12')
    rom[0x7fea:0x7fec] = bytes.fromhex('00 81')
    rom[0x7fee:0x7ff0] = bytes.fromhex('00 81')
    rom[0x7ffc:0x7ffe] = bytes.fromhex('00 80')
    return rom


def main():
    work = ROOT / '.build/snes-scheduler-selftest'
    work.mkdir(parents=True, exist_ok=True)
    cases = (
        ('wai-in-interrupt', bytes.fromhex('ee 00 00 cb 40')),
        ('long-interrupt', bytes.fromhex('ee 00 00 ea 80 fd')),
        # Rewrite the real interrupt return frame to resume another thread.
        # With S=$1FFB, PCL/PCH live at $1FFD/$1FFE. No host-PC shortcut may
        # discard the destination restored by RTI.
        ('rti-thread-switch', bytes.fromhex('a9 00 8d fd 1f a9 82 8d fe 1f 40')),
        # Toggle overscan each NMI while the main CPU actively polls a device.
        # The armed field deadline must move at V=0 in both directions.
        ('overscan-busy-switch', bytes.fromhex('ee 00 00 ad 00 00 29 01 0a 0a 8d 33 21 40')),
        # NMI unmasks IRQ and waits for its handler. IRQ must preempt this
        # live NMI frame; waiting for its RTI deadlocks the authored guest.
        ('irq-inside-nmi', bytes.fromhex('ee 00 00 9c 10 00 a9 20 8d 09 42 9c 0a 42 a9 a1 8d 00 42 58 ad 10 00 f0 fb 78 a9 81 8d 00 42 ee 01 00 40')),
    )
    rows, profiles = [], {}
    for pal in (False, True):
        standard = 'pal' if pal else 'ntsc'
        for name, handler in cases + ((('pal-vblank-irq-300', bytes.fromhex('ee 02 00 ad 11 42 40')),)
                                      if pal else ()):
            folder = work / (standard + '-' + name)
            folder.mkdir(exist_ok=True)
            path = folder / 'authored.sfc'
            authored = cartridge(handler, pal, irq=name == 'pal-vblank-irq-300')
            if name == 'rti-thread-switch':
                authored[0x200:0x207] = bytes.fromhex('ee 01 00 cb 80 fa ea')
            if name == 'overscan-busy-switch':
                end=authored.index(bytes.fromhex('cb 80 fd'))
                authored[end:end+5]=bytes.fromhex('ad 12 42 80 fb')
            if name=='irq-inside-nmi':
                end=authored.index(bytes.fromhex('cb 80 fd'))
                authored[end:end+12]=bytes.fromhex('9c 00 00 9c 01 00 9c 10 00 cb 80 fd')
                authored[0x200:0x209]=bytes.fromhex('48 ad 11 42 ee 10 00 68 40')
                authored[0x7fee:0x7ff0]=bytes.fromhex('00 82')
            path.write_bytes(authored)
            rom = read_snes_rom(path)
            profiles[rom.sha256] = {'id': 'fixture-' + standard + '-' + name, 'title': name,
                                    'legacy_functions': False, 'standard': standard}
            rows.append((name, pal, path, folder))

    def exercise(row):
        name, pal, path, folder = row
        exe = prepare16(path, 'snes', title=name, emit=lambda text: None)
        native = probe16(exe, folder, 40)
        reference = probe16(exe, folder, 40, reference=True)
        differences = reference_differences('snes', native, reference)
        assert not differences, (name, differences)
        # The first field ends at V=225, followed by 39 full fields. There is
        # no DMA in either fixture, so only an instruction's bus overshoot is
        # allowed. The old interrupt loop ran to its step cap instead.
        lines = 312 if pal else 262
        expected = 225 * 1364 + 39 * lines * 1364
        if not pal:
            expected -= 19 * 4           # line 240 of an NTSC console's odd fields is 4 clocks short: 19 of these 39
        if name=='overscan-busy-switch':expected+=15*1364
        assert 0 <= native['master_cycles'] - expected < 64, (name, native['master_cycles'], expected)
        # None of these authored cartridges reads or writes an APU port.
        # Its independent clock must still run for every completed frame,
        # including time parked in WAI, from power-on rather than first I/O.
        apu_expected = native['master_cycles'] * 1025280 // 21281370 if pal else native['master_cycles'] * 17088 // 357368
        # PAL carries fractions; retained NTSC mapping floors each field.
        assert apu_expected-(0 if pal else 40) <= native['apu_cycles'] < apu_expected + 64, (name, native['apu_cycles'],apu_expected)
        assert not native['audio_output_underflows'] and not native['audio_ring_dropped'], name
        assert not native['interpreted_opcodes'], name
        assert 0 < native['native_entries'] < 1000000, name
        assert native['video_standard'] == ('pal' if pal else 'ntsc') and native['field_lines'] == lines
        if name == 'pal-vblank-irq-300':
            assert native['irq_latches'] == 39 and not native['irq_overshot'], native
            assert native['native_entries'] > 150, name  # actual IRQ handlers ran
        if name == 'wai-in-interrupt':
            assert native['native_entries'] < 300, name  # parked ticks aren't retired instructions
            assert native['cpu_pc'] == 0x8104, name  # the instruction after WAI
        if name == 'rti-thread-switch':
            assert native['cpu_pc'] == 0x8204, name  # restored guest destination
        if name=='overscan-busy-switch':
            assert native['beam_line']==240 and native['active_raster_height']==239, native
            assert native['captured_rows']==239, native
        if name=='irq-inside-nmi':
            expected_pc=0x8000+path.read_bytes().index(bytes.fromhex('cb 80 fd'))+1
            assert native['cpu_pc']==expected_pc,(name,hex(native['cpu_pc']),hex(expected_pc))
            assert native['irq_latches']==39 and not native['irq_overshot'],native
        return {'fixture': name, 'standard': 'pal' if pal else 'ntsc', 'frames': 40, 'differences': differences,
            'expected_master_cycles': expected, 'master_cycles': native['master_cycles'],
            'native_entries': native['native_entries'], 'interpreted_opcodes': native['interpreted_opcodes'],
            'cpu_pc': native['cpu_pc'], 'apu_cycles': native['apu_cycles'],
            'apu_without_port_io': True, 'irq_latches': native['irq_latches'], 'passed': True}
    # All authored identities are installed once, before concurrent builds.
    # No worker mutates the global catalogue or observes a half-patched one.
    with patch.dict(supernintendo.PROFILES, profiles), ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(exercise, rows))
    atomic_json(work / 'results.json', results)
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
