/* What native/psxr_machine/psxr_main.c calls of its engine, for a build without it (tools/psxr_controls_selftest.py): our own
 * declarations, of these calls only. The headers of the engine's names include this one. Original Retro-Recomp code: MIT. */
#pragma once
#include <stddef.h>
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
const uint16_t *gpu_get_vram(void);
int fntrace_is_game_started(void);
/* No disc to change and no state to keep: the check is of the keys. */
typedef struct { uint32_t gpr[32]; } CPUState;
typedef void (*savestate_checkpoint_fn)(const CPUState *cpu, uint32_t bios, uint32_t entry);
enum { BOOT_STATE_HEADER_WIRE_BYTES = 36, BS_SEC_RAM = 2, BS_SEC_VRAM = 8, SAVESTATE_QUICK_SLOT = 12 };
int cdrom_disc_roster_count(void);
int cdrom_disc_selected(void);
int cdrom_disc_select(int disc);
int boot_state_save_buffer(const CPUState *cpu, uint32_t bios, uint32_t entry, uint8_t **data, size_t *size);
int boot_state_save_buffer_raw(const CPUState *cpu, uint32_t bios, uint32_t entry, uint8_t **data, size_t *size);
int boot_state_check_buffer_any_build(const uint8_t *data, size_t size, uint32_t bios, uint32_t entry, char *why, size_t room);
void savestate_configure(const char *folder, uint32_t bios, uint32_t entry, const char *token, uint32_t words);
void savestate_get_integrity(uint32_t *bios, uint32_t *entry);
int savestate_disc_scope(void);
void savestate_set_disc_scope(int disc);
int savestate_slot_path(int slot, char *out, size_t room);
int savestate_request_checkpoint(savestate_checkpoint_fn take);
int savestate_request_load(int slot);
int savestate_pending(void);
int savestate_take_load_completed(void);
void psx_frontend_on_savestate_loaded(void);
void cdrom_accelerate_after_savestate(void);
