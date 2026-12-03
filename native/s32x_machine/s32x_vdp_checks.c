/* The Mega Drive picture chip as a 32X game stages it: the address bits of the window's and the sprites' tables that each width ignores
   (tools/s32x_join_selftest.py; the cases are those of the Mega Drive's own check of the same fix). Test only. */
#include <stdio.h>
#include <string.h>
#include "video/genesis_vdp.h"
extern int gvdp_render_scanline_latched(GVDP *, int, uint8_t *, uint16_t, uint16_t);
unsigned machine_vdp_phase(void) { return 0; }
static uint8_t line[GVDP_MAX_WIDTH];
static unsigned done, wrong;

static void expect(const char *what, unsigned h40, unsigned value, unsigned colour)
{
    ++done;
    if (line[16] == colour) return;
    ++wrong;
    printf("%s, %u columns, register %02x: colour %u, wanted %u\n", what, h40 ? 40u : 32u, value, line[16], colour);
}
static void chip(GVDP *v, unsigned h40)
{
    gvdp_init(v);
    v->reg[1] = 0x40; v->reg[12] = h40 ? 0x81 : 0; v->reg[2] = 0x30; v->reg[3] = 0x20; v->reg[4] = 7; v->reg[13] = 0x3f; v->reg[16] = 1; v->reg[5] = 0x68;
}

int main(void)
{
    for (unsigned h40 = 0; h40 < 2; ++h40) {
        for (unsigned low = 0; low < 8; ++low) {                    /* register 3: the window below line 200; only the table at $8000 has a tile there */
            GVDP v;
            chip(&v, h40);
            v.reg[3] = (uint8_t)(0x20 | low); v.reg[18] = 0x80 | 25;
            memset(v.vram + 32, 0x55, 32);
            for (unsigned x = 0; x < 64; ++x) v.vram[0x8000 + 25 * (h40 ? 128 : 64) + 2 * x + 1] = 1;
            gvdp_render_scanline_latched(&v, 200, line, 0, 0);
            expect("window", h40, v.reg[3], low >> (h40 ? 2 : 1) ? 0 : 5);
        }
        for (unsigned low = 0; low < 4; ++low) {                    /* register 5: one sprite, in the table at $C000 */
            GVDP v;
            chip(&v, h40);
            v.reg[5] = (uint8_t)(0x60 | low);
            memset(v.vram + 32, 0x66, 32);
            v.vram[0xc001] = 128 + 8; v.vram[0xc005] = 1; v.vram[0xc007] = 128 + 16;
            gvdp_render_scanline_latched(&v, 8, line, 0, 0);
            expect("sprites", h40, v.reg[5], (h40 ? low >> 1 : low) ? 0 : 6);
        }
    }
    printf("tables of the picture chip: %u answers, %u wrong\n", done, wrong);
    return wrong != 0;
}
