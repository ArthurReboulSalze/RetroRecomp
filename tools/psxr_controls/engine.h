/* What native/psxr_machine/psxr_main.c and psxr_video.c call of their engine, for a build without it (tools/psxr_controls_selftest.py): our own
 * declarations, of these calls only. The headers of the engine's names include this one. Original Retro-Recomp code: MIT. */
#pragma once
#include <stddef.h>
#include <stdint.h>
typedef void (*gpu_vblank_cb)(void);
typedef struct { uint32_t display_x, display_y, width, height, screen_height; int disabled, depth24; } GpuDisplayInfo;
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
int memcard_export_raw(int slot, uint8_t *to);
int memcard_import_raw(int slot, const uint8_t *from);
const uint8_t *spu_get_ram(void);
typedef struct { int active; } SpuVoiceState;
typedef struct { uint32_t endx; } SpuGlobalState;
void spu_get_voice_state(int voice, SpuVoiceState *out);
void spu_get_global_state(SpuGlobalState *out);
void timers_get_snapshot(uint16_t counter[3], uint32_t mode[3], uint16_t target[3], int32_t line[3], uint32_t part[3]);
uint32_t cdrom_snapshot_bytes(void);
void cdrom_snapshot_write(uint8_t *out);
extern uint64_t psx_cycle_count;
void sio_set_pad_connected(int slot, int connected);
void sio_set_pad_state_slot(int slot, uint16_t released);
void sio_set_pad_sticks(int slot, uint8_t lx, uint8_t ly, uint8_t rx, uint8_t ry);
uint16_t sio_get_pad_buttons_slot(int slot);
int sio_get_pad_analog(int slot);
int sio_get_pad_mode_locked(int slot);
int sio_toggle_pad_mode(int slot);
void sio_get_pad_rumble(int slot, uint8_t *small, uint8_t *large);
const uint16_t *gpu_get_vram(void);
/* A light gun: the place as thousandths of the console's picture, where the engine's own guncon_map.h counts the beam. */
enum { SIO_DEVICE_PAD = 0, SIO_DEVICE_GUNCON = 3, GUNCON_NO_LIGHT_X = 1, GUNCON_NO_LIGHT_Y = 10 };
void sio_set_port_device(int slot, int kind);
int sio_get_port_device(int slot);
void sio_set_guncon_state(int slot, uint16_t buttons, uint16_t x, uint16_t y);
int psx_video_timing_is_pal(void);
void gpu_get_crtc_debug(uint32_t *x1, uint32_t *x2, uint32_t *y1, uint32_t *y2, uint32_t *hres1, uint32_t *hres2);
int guncon_map_pointer(double fx, double fy, uint32_t x1, uint32_t x2, uint32_t y1, uint32_t y2, int pal, uint16_t *gx, uint16_t *gy);
uint16_t guncon_host_buttons(int trigger, int a, int b, int no_light, int offscreen_shot, int *out_no_light);
int fntrace_is_game_started(void);
/* No disc to change and no state to keep: the check is of the keys. */
typedef struct { uint32_t gpr[32], pc, hi, lo, cop0[32], gte_data[32], gte_ctrl[32]; } CPUState;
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
/* Its renderers: a CPU that draws nothing, and a graphics card as RR_CARD says (engine.c). */
struct SDL_Window;
enum { GR_BACKEND_OPENGL = 1, SW_MAX_INTERNAL_SCALE = 4 };
void gr_set_backend(int backend);
void gr_init(uint16_t *vram);
void gr_set_scale(int scale);
int gr_scale(void);
void gr_set_texture_filter(int filter);
int gl_renderer_init_context(struct SDL_Window *window);
void *card_address(const char *name);
#define RR_GL_ADDRESS card_address      /* psxr_video.c asks it for OpenGL's functions */
void gl_renderer_shutdown(void);
void gl_renderer_set_swap_interval(int interval);
void gl_renderer_set_cpu_auth_dual(int on);
void gl_renderer_set_dithering(int mode);
int gl_renderer_capture_display_hires(uint32_t *out, int pitch, int x, int y, int w, int h);
void sw_set_faithful_authority(int on);
void sw_renderer_set_scale(int scale);
int sw_renderer_scale(void);
void sw_vram_transfer_in(int x, int y, int w, int h, const uint16_t *data);
int sw_render_display_hires(uint32_t *out, int pitch, int x, int y, int w, int h);
void gte_geometry_correction_set(int on);
void gpu_texture_correction_set(int on);
