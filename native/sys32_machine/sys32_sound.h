/* The sound board of the Sega System 32 (sys32_sound.c); its hooks with the rest of the board are in sys32_board.h. Original RetroRecomp code: MIT. */
#ifndef SYS32_SOUND_H
#define SYS32_SOUND_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The RF5C68's own crystal; the output has the rate of the YM3438s (8,053,975 Hz / 144), two channels. */
enum { SYS32_PCM_HERTZ = 12500000, SYS32_AUDIO_RATE = 55930 };

/* The stereo samples made since the last call, up to the present moment. Valid until the next access of the sound board. */
const int16_t *sys32_sound_take(size_t *frames);

#ifdef __cplusplus
}
#endif
#endif
