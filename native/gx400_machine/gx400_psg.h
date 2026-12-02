/* The sound of the older GX400 boards: two AY-3-8910 with their RC filters, and the K005289, two voices that read their waveforms in a PROM.
 *
 * The counters of the AY are the neutral chip's (native/ay38910). What it does not give is here: the analogue levels of its DAC, alone and three on one output, and its
 * I/O ports, after MAME's src/devices/sound/ay8910.cpp (BSD-3-Clause, Couriersud); the filters after flt_rc.cpp (BSD-3-Clause, Derrick Renaud, Couriersud);
 * the K005289 after k005289.cpp (BSD-3-Clause, Bryan McPhail); the gains after src/mame/konami/nemesis.cpp (BSD-3-Clause, Bryan McPhail). All at the revision of the
 * GX400 catalogue; see licenses/konami-gx400.md. */
#ifndef RR_GX400_PSG_H
#define RR_GX400_PSG_H
#include "ay38910/ay38910.h"
#include <stddef.h>
#include <stdint.h>

/* The clock of the K005289, 3.579545 MHz, is the unit of time: the AYs run on half of it. A sample is 64 of its clocks. */
#define GX400_PSG_STATE_BYTES 115u

typedef struct { Ay38910 chip; uint8_t regs[16], selected, active, last_enable; } gx400_ay;
typedef struct { int16_t counter; uint16_t frequency, pitch; uint8_t waveform, volume; } k005289_voice;
typedef struct {
    gx400_ay ay[2];
    k005289_voice voice[2];
    int32_t filter[3];                  /* the memory of the filter behind each channel of the second AY, 16.16 */
    uint8_t filtered;                   /* their capacitors are in */
    const uint8_t *prom;                /* board: 512 bytes, the low half of each counts */
    int32_t voices_gain;                /* board: 16.16 */
} gx400_psg;

void gx400_psg_init(gx400_psg *psg, const uint8_t *prom, int32_t voices_gain);
void gx400_ay_address(gx400_psg *psg, int ay, uint8_t value);
void gx400_ay_write(gx400_psg *psg, int ay, uint8_t value);
uint8_t gx400_ay_read(gx400_psg *psg, int ay, uint8_t port_a);          /* port_a: what the board gives the first one's input port */
void k005289_latch(gx400_psg *psg, int voice, unsigned address);        /* LD1, LD2: the period is on the address lines */
void k005289_trigger(gx400_psg *psg, int voice);                        /* TG1, TG2 */
void gx400_psg_set_filter(gx400_psg *psg, int in);
int32_t gx400_psg_sample(gx400_psg *psg);                               /* full scale 32768 */
void gx400_psg_state_get(const gx400_psg *psg, uint8_t *out);
int gx400_psg_state_set(gx400_psg *psg, const uint8_t *in);             /* 0: not one of ours, nothing changed */
#endif
