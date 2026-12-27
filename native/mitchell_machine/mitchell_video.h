/* The picture of Mitchell's Kabuki board: one map of 64 by 32 tiles of 8x8 and 127 sprites of 16x16.
 *
 * After MAME's src/mame/capcom/mitchell.cpp (BSD-3-Clause, copyright-holders: Nicola Salmoria) at the revision of the Mitchell catalogue; see
 * licenses/mitchell.md. */
#ifndef RR_MITCHELL_VIDEO_H
#define RR_MITCHELL_VIDEO_H
#include <stddef.h>
#include <stdint.h>

enum { MITCHELL_WIDTH = 384, MITCHELL_HEIGHT = 240, MITCHELL_PENS = 2048,
       MITCHELL_CHARS_BYTES = 0x100000, MITCHELL_SPRITES_BYTES = 0x40000 };

typedef struct {
    const uint8_t *codes;               /* 0x1000 bytes: the number of each tile, low byte first */
    const uint8_t *colors;              /* 0x800 bytes: its palette of 16 and its mirror */
    const uint8_t *objects;             /* 0x1000 bytes: 32 a sprite, four of them used */
    int flip;                           /* the picture turned half a turn, for a table */
} mitchell_picture;

/* The two graphics ROMs, taken apart once. */
void mitchell_video_init(const uint8_t *chars, const uint8_t *sprites);
void mitchell_draw(const mitchell_picture *video, uint16_t *pens);              /* MITCHELL_WIDTH x MITCHELL_HEIGHT numbers of colour */
#endif
