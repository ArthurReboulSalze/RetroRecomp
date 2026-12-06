/* The sound Z80 of a Mega-CD on the piece the arcade boards share (native/z80_board_cpu.h), scheduled by the engine one step at a time (Retro-Recomp's own code,
 * MIT). The instance owns the registers; the engine keeps the clock (`g_z80.cyc`) and the bus. An accepted interrupt is a step of its own. */
#include "megacd_machine.h"
#include "megacd_z80.h"
#include "z80_board_cpu.h"

RR_BOARD_Z80(0)

/* The bus of the engine: the 8 KiB of sound RAM, the chips, and the window on the main 68000's memory, with its waits. */
uint8_t rr_bz0_read(uint16_t address) { return sms_read8(address); }
void rr_bz0_write(uint16_t address, uint8_t value) { sms_write8(address, value); }
uint8_t rr_bz0_port_in(uint16_t port) { (void)port; return 0xff; }                  /* no I/O space on this machine */
void rr_bz0_port_out(uint16_t port, uint8_t value) { (void)port; (void)value; }
int rr_bz0_code_location(uint16_t address, uint32_t *offset) { (void)address; (void)offset; return 0; }      /* it has no ROM */
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    (void)m1;
    if (address >= 0x4000u) return 0;
    *byte = rr_megacd()->bus.z80_ram[address & 0x1fffu];
    return 1;
}
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }                               /* nothing drives the bus */

void rr_megacd_z80_start(void) { rr_bz0_ops.init(); }
void rr_megacd_z80_step(void) { g_z80.cyc += rr_bz0_ops.step(); }
void rr_megacd_z80_irq(int raised) { rr_bz0_ops.set_irq(raised); }
void rr_megacd_z80_reset(void) { rr_bz0_ops.reset(); }
void rr_megacd_z80_counts(uint64_t *native, uint64_t *interpreted)
{
    *native = *rr_bz0_ops.native_instructions;
    *interpreted = *rr_bz0_ops.interpreted_instructions;
}
static void no_rom(uint32_t offset) { (void)offset; }              /* this Z80 runs its RAM only */
void rr_megacd_z80_each(void (*ram)(uint16_t address, const uint8_t bytes[4])) { rr_bz0_ops.each_seen(no_rom, ram); }
void rr_megacd_z80_observe(int on) { *rr_bz0_ops.observe = on; }
void rr_megacd_z80_seen(FILE *file) { rr_bz0_ops.report_seen(file); }
void rr_megacd_z80_state(uint8_t block[RR_MEGACD_Z80_STATE]) { rr_bz0_ops.state_get(block); }
int rr_megacd_z80_state_set(const uint8_t block[RR_MEGACD_Z80_STATE]) { return rr_bz0_ops.state_set(block); }
uint16_t rr_megacd_z80_pc(void) { return rr_bz0_ops.reg(7); }

_Static_assert(RR_MEGACD_Z80_STATE == RR_BOARD_Z80_STATE_BYTES, "the state block of the shared Z80 changed");
