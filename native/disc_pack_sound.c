/* One FLAC frame of CD audio, decoded for native/disc_pack.c (Retro-Recomp's own code, MIT, around dr_flac, public domain or MIT-0: a single header of the pinned libchdr).
 * Its memory is the caller's: no allocation goes to the system. The block's own CRC-32 is checked after, so dr_flac's checks are left out. */
#define DR_FLAC_IMPLEMENTATION
#define DRFLAC_API static
#define DRFLAC_PRIVATE static
#define DR_FLAC_NO_STDIO
#define DR_FLAC_NO_OGG
#define DR_FLAC_NO_CRC
#define DR_FLAC_NO_WCHAR
#include "dr_flac.h"

#include <stdint.h>
#include <string.h>

#include "disc_pack.h"

typedef struct { uint8_t *memory; size_t size, used; } Arena;

static void *take(size_t size, void *user)
{
    Arena *arena = user;
    size = (size + 63) & ~(size_t)63;
    if (size > arena->size - arena->used) return NULL;
    void *p = arena->memory + arena->used;
    arena->used += size;
    return p;
}
static void *take_more(void *p, size_t size, void *user) { (void)p; (void)size; (void)user; return NULL; }
static void give_back(void *p, void *user) { (void)p; (void)user; }

/* `out` receives `bytes` bytes of 16-bit little-endian stereo. `in` starts RR_DISC_FLAC_HEADER bytes before the frame: the stream's beginning is written there. */
int rr_disc_pack_flac(uint8_t *in, size_t frame_bytes, uint8_t *out, uint32_t bytes, uint8_t *memory, size_t memory_bytes)
{
    const uint32_t count = bytes / 4;
    const uint8_t head[RR_DISC_FLAC_HEADER] = {
        'f', 'L', 'a', 'C', 0x80, 0, 0, 34, (uint8_t)(count >> 8), (uint8_t)count, (uint8_t)(count >> 8), (uint8_t)count, 0, 0, 0, 0, 0, 0,
        0x0a, 0xc4, 0x42, 0xf0, 0, 0, (uint8_t)(count >> 8), (uint8_t)count};       /* 44,100 Hz, two channels, 16 bits, `count` samples */
    const size_t lost = (size_t)(-(intptr_t)memory & 63);
    Arena arena = {memory + lost, memory_bytes - lost, 0};
    const drflac_allocation_callbacks calls = {&arena, take, take_more, give_back};
    memcpy(in, head, sizeof head);
    drflac *flac = drflac_open_memory(in, frame_bytes + sizeof head, &calls);
    if (!flac || flac->channels != 2 || flac->bitsPerSample != 16) return 0;
    const int good = drflac_read_pcm_frames_s16(flac, count, (drflac_int16 *)(void *)out) == count;
    drflac_close(flac);
    return good;
}
