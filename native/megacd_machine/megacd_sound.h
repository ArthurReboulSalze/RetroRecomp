/* The sound of a Mega-CD, from the machine's timed events to one 44.1 kHz stereo stream (Retro-Recomp's own code, MIT; the YM2612 is ymfm, BSD-3-Clause).
 *
 * Four sources on the CD unit's 12.5 MHz clock: the YM2612 and the PSG of the Mega Drive (register writes), the RF5C164 and the CD audio (finished samples).
 * Each holds its last level until the next one, and an output sample is the mean of that level over its 1/44,100 s, in integers: the same stream on
 * every PC, whatever the steps it is taken in. */
#ifndef RR_MEGACD_SOUND_H
#define RR_MEGACD_SOUND_H
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { RR_MEGACD_AUDIO_RATE = 44100 };

void rr_megacd_sound_reset(void);
/* The three sinks of RrMegaCdSound (megacd_machine.h). */
void rr_megacd_sound_pcm(void *user, uint64_t clock, int16_t left, int16_t right);
void rr_megacd_sound_cdda(void *user, uint64_t clock, int16_t left, int16_t right);
void rr_megacd_sound_chip(void *user, uint64_t clock, uint8_t port, uint8_t value);
/* Every output sample that ends before `clock`, interleaved; returns the stereo frames written (what does not fit stays for the next call). */
size_t rr_megacd_sound_take(uint64_t clock, int16_t *out, size_t frames);
/* The state of the chips and of the sample under construction, right after everything was taken (a fixed size). The load changes nothing when it returns 0. */
size_t rr_megacd_sound_state_bytes(void);
void rr_megacd_sound_state_save(uint8_t *out);
int rr_megacd_sound_state_load(const uint8_t *in, size_t size);

#ifdef __cplusplus
}
#endif
#endif
