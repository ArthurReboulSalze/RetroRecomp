/* See megacd_gun.h. The sensor sees a whole line, as on the Mega Drive side: the interrupt is raised at the start of the line the gun points at, and the place in
 * the line is what the HV counter then gives. */
#include "megacd_gun.h"
#include "megacd_machine.h"
#include "retro_console16.h"
#define RR_MD_PAL RR_MEGACD_PAL
#include "md_timing.h"

uint32_t machine_z80_stamp(void);          /* the engine's: the time of the bus access, in master clocks from the start of the frame */

int rr16_visible_width(void) { return gvdp_active_width(&rr_megacd()->vdp); }
int rr16_raster_height(void) { return gvdp_screen_height(&rr_megacd()->vdp); }

uint16_t rr_megacd_hv(int v30, int h40)
{
    const uint32_t at = machine_z80_stamp();
    const uint16_t counter = (uint16_t)(rr_md_vcounter(at / RR_MD_MASTER_PER_LINE, v30) << 8 | rr_md_hcounter(at % RR_MD_MASTER_PER_LINE, h40));
#if RR16_GUN
    /* The level 2 handler is over when the mask is below its level again, or when another interrupt is taken (the machine's acknowledge). */
    if (((rr_megacd()->coordinator.cpu[0].state.regs.SR >> 8) & 7) < 2) rr16_md_gun_irq_end();
    return rr16_md_gun_hv(counter);
#else
    return counter;
#endif
}

int rr_megacd_input_line(FILE *file, RrMegaCdInput *line)
{
    char text[128];
    if (!fgets(text, sizeof text, file)) return 0;
    const int fields = sscanf(text, "%u %x %x %d %d %i", &line->frame, &line->pad1, &line->pad2, &line->x, &line->y, &line->gun);
    if (fields == 3) line->gun = -1;
    return fields == 3 || fields == 6;
}

void rr_megacd_aim(const RrMegaCdInput *line)
{
#if RR16_GUN
    if (line->gun < 0) return;
    rr16_gun_input((Rr16GunInput){.x = line->x, .y = line->y, .fire = line->gun & 1, .aux = (line->gun & 2) != 0, .secondary = (line->gun & 4) != 0,
                                  .start = (line->gun & 8) != 0, .offscreen = (line->gun & 16) != 0});
#else
    (void)line;
#endif
}
