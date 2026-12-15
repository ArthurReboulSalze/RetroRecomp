"""Cartridge RAM capability checks with authored headers."""
from types import SimpleNamespace
import unittest
from retrorecomp.megadrive_sram import layout


def rom(ram_type=0xf8, start=0x200001, end=0x203fff, device=0x20):
    data=bytearray(0x100000)
    data[0x1b0:0x1bc]=b'RA'+bytes((ram_type,device))+start.to_bytes(4,'big')+end.to_bytes(4,'big')
    return SimpleNamespace(data=data)


class CartridgeRamTests(unittest.TestCase):
    def test_all_declared_lanes_and_battery_types(self):
        for ram_type in (0xa0,0xb0,0xb8,0xe0,0xf0,0xf8):
            stride=2 if ram_type&0x10 else 1
            lane=(ram_type>>3)&1
            start=0x200000+(lane if stride==2 else 0)
            end=0x203fff-(not lane if stride==2 else 0)
            with self.subTest(ram_type=ram_type):
                actual=layout(rom(ram_type,start,end))
                self.assertEqual(actual['bytes'],8192 if stride==2 else 16384)
                self.assertEqual(actual['stride'],stride)
                self.assertEqual(actual['battery'],bool(ram_type&0x40))
                self.assertFalse(actual['overlays_rom'])

    def test_overlapping_and_one_byte_geometry(self):
        self.assertTrue(layout(rom(start=0x80001,end=0x803ff))['overlays_rom'])
        self.assertEqual(layout(rom(end=0x200001))['bytes'],1)
        self.assertEqual(layout(rom(end=0x21ffff))['bytes'],65536)

    def test_an_unusable_declaration_is_ignored_and_reported_not_refused(self):
        # A console never reads these header fields (a port and a hack with a copied or garbled
        # header). What cannot be mapped is dropped with the reason; the engine (gbus_sram_setup) maps nothing for it.
        for cartridge in (rom(start=0x200000),rom(end=0x203ffe),rom(end=0x220001),
                          rom(end=0x1fffff),rom(end=0x400001),rom(0xe0,0x200001),
                          rom(0xe8),rom(device=0x30),rom(0x00,0,0),rom(0xff,0xffffffff,0xffffffff)):
            with self.subTest(header=cartridge.data[0x1b0:0x1bc].hex()):
                actual=layout(cartridge)
                self.assertEqual({key:actual[key] for key in ('kind','bytes','battery')},{'kind':'none','bytes':0,'battery':False})
                note=actual['declared_and_ignored']
                self.assertEqual(note['start'],int.from_bytes(cartridge.data[0x1b4:0x1b8],'big'))
                self.assertTrue(note['reason'])

    def test_a_usable_or_absent_declaration_carries_no_note(self):
        self.assertNotIn('declared_and_ignored',layout(rom()))
        plain=SimpleNamespace(data=bytearray(0x100000))
        self.assertEqual(layout(plain),{'kind':'none','bytes':0,'battery':False})

    def test_eeprom_is_not_parallel_ram(self):
        actual=layout(rom(0xe8,end=0x200001,device=0x40))
        self.assertEqual(actual['kind'],'eeprom')
        self.assertFalse(actual['implemented'])
        self.assertEqual(actual['bytes'],0)


if __name__=='__main__':unittest.main()
