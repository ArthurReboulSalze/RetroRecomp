/* What native/psxr_machine/psxr_main.c calls of its engine, for a build without it (tools/psxr_controls_selftest.py): our own
 * declarations, of these calls only. The six headers of the engine's names include this one. Original Retro-Recomp code: MIT. */
#pragma once
#include <stdint.h>
typedef void (*gpu_vblank_cb)(void);
typedef struct { uint32_t width, height, screen_height; int disabled, depth24; } GpuDisplayInfo;
typedef struct { const char *path; int enabled; } MemcardSlotConfig;
enum { MEMCARD_SIZE = 131072 };
extern uint32_t g_psx_vblank_cycles;
void psx_execution_counts(uint64_t *native, uint64_t *interpreted, uint64_t *missed);
void gpu_set_vblank_callback(gpu_vblank_cb callback);
void gpu_get_display_info(GpuDisplayInfo *info);
uint32_t gpu_display_pixel_argb(const GpuDisplayInfo *info, uint32_t x, uint32_t y);
void gpu_depth24_stage_scanout(const GpuDisplayInfo *info, uint32_t *out, uint32_t pitch, int field);
uint32_t spu_output_pop(int16_t *out, uint32_t frames);
void memcard_init_slots(const char *folder, const MemcardSlotConfig slots[2]);
int memcard_is_present(int slot);
void memcard_flush_all(void);
void sio_set_pad_connected(int slot, int connected);
void sio_set_pad_state_slot(int slot, uint16_t released);
void sio_set_pad_sticks(int slot, uint8_t lx, uint8_t ly, uint8_t rx, uint8_t ry);
uint16_t sio_get_pad_buttons_slot(int slot);
int sio_get_pad_analog(int slot);
int sio_get_pad_mode_locked(int slot);
int sio_toggle_pad_mode(int slot);
void sio_get_pad_rumble(int slot, uint8_t *small, uint8_t *large);
