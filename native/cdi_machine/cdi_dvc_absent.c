/* The Digital Video cartridge, absent (Retro-Recomp's own code, MIT). The machine is the base player: the engine's own model of the cartridge and
 * its MPEG decoders are not compiled, and these answers are those of a player with nothing in the slot. */
#include <stddef.h>
#include <string.h>

#include "dvc.h"

int dvc_init(dvc *d, int on, const uint8_t *rom, size_t size) {
    (void)rom;
    (void)size;
    memset(d, 0, sizeof *d);
    return !on;                 /* it cannot be plugged in */
}

void dvc_free(dvc *d) { (void)d; }
void dvc_reset(dvc *d) { (void)d; }
uint8_t *dvc_mem(dvc *d, uint32_t addr) { (void)d; (void)addr; return NULL; }
int dvc_read8(dvc *d, uint32_t addr, uint8_t *v) { (void)d; (void)addr; (void)v; return 0; }
int dvc_read16(dvc *d, uint32_t addr, uint16_t *v) { (void)d; (void)addr; (void)v; return 0; }
int dvc_write8(dvc *d, uint32_t addr, uint8_t v) { (void)d; (void)addr; (void)v; return 0; }
int dvc_write16(dvc *d, uint32_t addr, uint16_t v) { (void)d; (void)addr; (void)v; return 0; }
void dvc_dma_in(dvc *d, int chip, const uint8_t *data, size_t n) { (void)d; (void)chip; (void)data; (void)n; }
int dvc_irq(const dvc *d) { (void)d; return 0; }
int dvc_vector(const dvc *d) { (void)d; return 0; }
void dvc_line(dvc *d) { (void)d; }
void dvc_field(dvc *d) { (void)d; }
const uint32_t *dvc_video_line(dvc *d, int y, int w) { (void)d; (void)y; (void)w; return NULL; }
int dvc_audio(dvc *d, int16_t *out, int n) { (void)d; (void)out; (void)n; return 0; }
