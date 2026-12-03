"""Private cartridge bus adaptation. Declared circuits never borrow game code."""
from .gun16_runtime import replace

REPORT_FIELDS = ('eeprom_kind', 'eeprom_writes', 'cartridge_state_hash')

# The engine counts its master clocks in 32 bits: they turn over after 80 s of play, and the EEPROM ignores a time that goes back, so a write would never end.
# Its time is the one nearest to its last one that the count can mean: it needs no field in a state, and frees the chip of an older state.
CLOCK = '''static uint64_t rr_cart_time(uint32_t count) {
    if(!RR_MD_EEPROM_KIND)return count;
    uint64_t last=rr_md_cart_state()->eeprom.last_tick;
    return last+(uint64_t)(int64_t)(int32_t)(count-(uint32_t)last);
}
'''


def bus(source):
    # Header comes first for its compile-time clock/board declarations.
    source = '#include "md_cart.h"\n' + source
    source = replace(source, '/* ---- Controllers:', '#include "md_cart.inc"\n\n/* ---- Controllers:')
    source = replace(source, 'return b->sram_present && (b->sram_enabled&1u)',
                     'return b->sram_present && b->sram_stride && (b->sram_enabled&1u)')
    for function, width, write, peek in (
        ('gbus_read16',2,False,False), ('gbus_peek16',2,False,True),
        ('gbus_read8',1,False,False), ('gbus_peek8',1,False,True),
        ('gbus_write16',2,True,False), ('gbus_write8',1,True,False)):
        start = source.index(f'{function}(')
        pos = source.index('{',start)+1
        hook = (f'\n    if(rr_cart_write(b,a,v,{width}))return;' if write else
                f'\n    unsigned cart_value; if(rr_cart_read({"(GenesisBus *)b" if peek else "b"},a,&cart_value,{int(peek)}))return ({"uint16_t" if width==2 else "uint8_t"})cart_value;')
        source = source[:pos]+'\n    a &= 0xFFFFFFu;'+hook+source[pos:]
    # SRAM overlay registers do not enable serial memory as parallel RAM.
    source = source.replace('b->sram_enabled = (uint8_t)(v & 3);',
                            'if(!RR_MD_EEPROM_KIND)b->sram_enabled = (uint8_t)(v & 3);')
    # The multitaps: the J-Cart goes before the cartridge hooks above; the Team Player and the 4 Way Play are the ports'.
    from .megadrive_multitap import bus as multitap_bus
    return multitap_bus(source)


def machine(source):
    source = '#include "md_cart.h"\n' + CLOCK + source
    source = replace(source,'        m->master_cycle += MASTER_PER_LINE;',
                     '        m->master_cycle += MASTER_PER_LINE;\n'
                     '        rr_md_cart_advance(&m->bus,rr_cart_time(m->master_cycle));')
    return source + '\nuint64_t machine_cart_stamp(void) { return rr_cart_time(g_machine.master_cycle + machine_vdp_phase()); }\n'
