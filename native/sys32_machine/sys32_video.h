/* The picture of the Sega System 32: four tile planes (two zoomed, two with row scroll), text, bitmap, background, the zoomed sprites in
 * their two frame buffers, and the mixer. Adapted from MAME's src/mame/sega/segas32_v.cpp (BSD-3-Clause, copyright-holders: Aaron Giles;
 * licenses/sys32-mame.md). */
#ifndef SYS32_VIDEO_H
#define SYS32_VIDEO_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { SYS32_WIDTH = 416, SYS32_HEIGHT = 224 };

/* The player's own graphics ROMs, as the converter assembled them (the order of the files' bytes). */
typedef struct Sys32Graphics {
    const uint8_t *tiles, *sprites;
    uint32_t tiles_bytes, sprites_bytes;
} Sys32Graphics;

extern Sys32Graphics sys32_graphics;

/* The sprite frame buffers, 0xFFFF where nothing was drawn. Part of the machine's state: a game may keep a buffer for many frames. */
extern uint16_t sys32_sprite_frame[2][SYS32_HEIGHT][SYS32_WIDTH];
/* Beside each buffer, per pixel: 1 where a sprite that may blend with a layer below drew (its palette bits above the sprite group clear).
 * Erased with its buffer, swapped with it, part of the state as well. */
extern uint8_t sys32_sprite_blend[2][SYS32_HEIGHT][SYS32_WIDTH];

/* Draws the picture of the moment into 416x224 pixels 0x00RRGGBB (the pitch is 416); returns the width the board shows, 416 or 320. */
int sys32_video_draw(uint32_t *pixels);

#ifdef __cplusplus
}
#endif
#endif
