/* A console that does nothing, in the engine's place under native/psxr_machine/psxr_main.c: it ends a frame, releases both pads as the
 * engine does in its hidden mode, and keeps the pad words it is given (tools/psxr_controls_selftest.py). Original Retro-Recomp code: MIT. */
#include <SDL.h>
#include <windows.h>
#include <stdbool.h>
#include <stdio.h>
#include "engine.h"
uint32_t g_psx_vblank_cycles = 564480;
static gpu_vblank_cb vblank;
static uint16_t pads[2] = {0xFFFF, 0xFFFF};
static int analog[2], analog_asked[2];
#ifdef RR_RUSSIAN_KEYBOARD              /* a keyboard whose letters are not Latin, for this program alone: what Windows answers SDL of each letter's key */
static UINT WINAPI russian(UINT code, UINT kind) {
    static UINT (WINAPI *windows)(UINT, UINT);
    if (!windows) windows = (UINT (WINAPI *)(UINT, UINT))(void *)GetProcAddress(GetModuleHandleW(L"user32.dll"), "MapVirtualKeyW");
    return kind == MAPVK_VK_TO_CHAR && code >= 'A' && code <= 'Z' ? 0x0410 + (code - 'A') : windows(code, kind);
}
UINT (WINAPI *__imp_MapVirtualKeyW)(UINT, UINT) = russian;       /* the name every call of it goes through */
#endif
void rr_psxr_vblank(gpu_vblank_cb callback);
void rr_psxr_cards(const char *folder, const MemcardSlotConfig slots[2]);
__declspec(dllimport) DWORD WINAPI rr_psxr_module(HMODULE module, wchar_t *out, DWORD size);      /* as Windows declares the name it replaces */
/* The mode changes some frames after the press, as the engine's does when the game next reads its pads. */
uint8_t *memory_get_ram_ptr(void);
uint64_t psx_cycle_count;
static void end_of_frame(void) {
    uint32_t *ram = (uint32_t *)memory_get_ram_ptr();
    ram[psx_cycle_count++ % 1000] += (pads[0] | (uint32_t)pads[1] << 16) * 2654435761u;
    pads[0] = pads[1] = 0xFFFF;
    for (int p = 0; p < 2; ++p) if (analog_asked[p] && !--analog_asked[p]) analog[p] = !analog[p];
}
/* RR_FREE_BIOS: a game whose only BIOS is the free one. The engine then looks for this name beside its program, whatever path it is given. */
int psx_bios_has_selectable(void) { return !SDL_getenv("RR_FREE_BIOS"); }
static int free_bios_there(void) {
    char held[16] = "";
    FILE *file = fopen("bios/openbios.bin", "rb");
    if (file) { held[fread(held, 1, sizeof held - 1, file)] = 0; fclose(file); }
    return !strcmp(held, "not read");
}
int SDL_main(int argc, char *argv[]) {
    (void)argc; (void)argv;
    wchar_t own[1024];
    if (free_bios_there() == psx_bios_has_selectable()) return 7;
    if (!rr_psxr_module(NULL, own, 1024)) return 8;             /* dropped by the linker once: psxr_main.c, module_kept */
    rr_psxr_cards("cards", (const MemcardSlotConfig[2]){{NULL, 1}, {NULL, 1}});
    rr_psxr_vblank(end_of_frame);
    /* RR_SLOW: how long each frame takes, in thousandths of a second: a PC that does not follow */
    const int slow = SDL_getenv("RR_SLOW") ? SDL_atoi(SDL_getenv("RR_SLOW")) : 0;
    for (int frame = 0; frame < 8000; ++frame, SDL_Delay((Uint32)slow)) {
        if (frame == 40 && SDL_getenv("RR_RESTART") && SDL_getenv("RR_RESTART")[0]) {       /* RR_RESTART: Shift+F1 there, once: the program that follows finds it empty */
            SDL_Event event = {.type = SDL_KEYDOWN};
            event.key.keysym.scancode = SDL_SCANCODE_F1; event.key.keysym.mod = KMOD_LSHIFT;
            SDL_setenv("RR_RESTART", "", 1);
            SDL_PushEvent(&event);
        }
        vblank();                               /* psxr_main.c ends the process at the last frame of a check */
    }
    return 9;
}
void gpu_set_vblank_callback(gpu_vblank_cb callback) { vblank = callback; }
/* RR_SHORT: a picture of 224 rows, 8 rows down a television's 240, as many games have: the rows a light gun is aimed in are then not those shown (Overscan crop). */
static int rows_cut(void) { static int asked = -1; if (asked < 0) asked = SDL_getenv("RR_SHORT") ? 8 : 0; return asked; }
void gpu_get_display_info(GpuDisplayInfo *info) { *info = (GpuDisplayInfo){0, 0, 320, 240u - 2u * (unsigned)rows_cut(), 240, 0, 0}; }
uint32_t gpu_display_pixel_argb(const GpuDisplayInfo *info, uint32_t x, uint32_t y) { (void)info; return x ^ y; }
void gpu_depth24_stage_scanout(const GpuDisplayInfo *info, uint32_t *out, uint32_t pitch, int field) { (void)info; (void)out; (void)pitch; (void)field; }
void psx_execution_counts(uint64_t *native, uint64_t *interpreted, uint64_t *missed) { if (native) *native = 0; if (interpreted) *interpreted = 0; if (missed) *missed = 0; }
uint32_t spu_output_pop(int16_t *out, uint32_t frames) { (void)out; (void)frames; return 0; }
void memcard_init_slots(const char *folder, const MemcardSlotConfig slots[2]);
static int card_lost;       /* CARD_LOST: the card's file cannot be opened; a match's blank one can */
int memcard_is_present(int slot) { return !slot && !card_lost; }
/* For a match: a card in memory that starts as its file is, and a console whose memory follows both pads. */
int rr_card_held;
unsigned rr_breaks_answered;
int rr_answer_break(void *cpu, uint32_t pc) { (void)cpu; (void)pc; return 0; }
static uint8_t card[MEMCARD_SIZE], scratchpad[1024];
uint8_t *g_psx_scratchpad = scratchpad;
const uint8_t *spu_get_ram(void) { static uint8_t ram[512 << 10]; return ram; }
void spu_get_voice_state(int voice, SpuVoiceState *out) { out->active = voice; }
void spu_get_global_state(SpuGlobalState *out) { out->endx = 0; }
void timers_get_snapshot(uint16_t counter[3], uint32_t mode[3], uint16_t target[3], int32_t line[3], uint32_t part[3]) { (void)counter; (void)mode; (void)target; (void)line; (void)part; }
uint32_t cdrom_snapshot_bytes(void) { return 0; }
void cdrom_snapshot_write(uint8_t *out) { (void)out; }
int memcard_export_raw(int slot, uint8_t *to) { memcpy(to, card, sizeof card); return slot; }
int memcard_import_raw(int slot, const uint8_t *from) { memcpy(card, from, sizeof card); return slot; }
void memcard_flush_all(void) {}
void sio_set_pad_connected(int slot, int connected) { (void)slot; (void)connected; }
void sio_set_pad_state_slot(int slot, uint16_t released) {
#ifdef RR_BREAK_CROSS                   /* the check's own control: a pad that never gets Cross must be seen */
    released |= 1 << 14;
#endif
    pads[slot] = released;
}
void sio_set_pad_sticks(int slot, uint8_t lx, uint8_t ly, uint8_t rx, uint8_t ry) { (void)slot; (void)lx; (void)ly; (void)rx; (void)ry; }
uint16_t sio_get_pad_buttons_slot(int slot) { return pads[slot]; }
int sio_get_pad_analog(int slot) { return analog[slot]; }
int sio_get_pad_mode_locked(int slot) { (void)slot; return 0; }
int sio_toggle_pad_mode(int slot) {
#ifdef RR_BREAK_CROSS                   /* nor one that says yes to Analog and never changes */
    (void)slot;
#else
    analog_asked[slot] = 5;
#endif
    return 1;
}
/* The light gun (PSX-SPX: 63h 5Ah, the buttons low when pressed, the place). RR_GUN_LOG: a file of what each port was given, a line a change. */
static int device[2];
static uint8_t gun[2][8];
void sio_set_port_device(int slot, int kind) { device[slot] = kind; }
int sio_get_port_device(int slot) { return device[slot]; }
void sio_set_guncon_state(int slot, uint16_t buttons, uint16_t x, uint16_t y) {
    const uint8_t now[8] = {0x63, 0x5A, buttons & 255, buttons >> 8, x & 255, x >> 8, y & 255, y >> 8};
    const char *path = SDL_getenv("RR_GUN_LOG");
    if (memcmp(gun[slot], now, 8) && path) {
        FILE *log = fopen(path, "a");
        if (log) { fprintf(log, "%d %04x %d %d\n", slot + 1, buttons, x, y); fclose(log); }
    }
    memcpy(gun[slot], now, 8);
}
void rr_port_answer(int slot, uint8_t out[8]);
void rr_port_answer(int slot, uint8_t out[8]) { memcpy(out, gun[slot], 8); }
int psx_video_timing_is_pal(void) { return 0; }
void gpu_get_crtc_debug(uint32_t *x1, uint32_t *x2, uint32_t *y1, uint32_t *y2, uint32_t *hres1, uint32_t *hres2) { *x1 = *x2 = *y1 = *y2 = *hres1 = *hres2 = 0; }
int guncon_map_pointer(double fx, double fy, uint32_t x1, uint32_t x2, uint32_t y1, uint32_t y2, int pal, uint16_t *gx, uint16_t *gy) {
    (void)x1; (void)x2; (void)y1; (void)y2; (void)pal;
    const int lit = fx >= 0 && fx <= 1 && fy >= 0 && fy <= 1;
    *gx = lit ? (uint16_t)(2 + fx * 1000) : GUNCON_NO_LIGHT_X;
    *gy = lit ? (uint16_t)(fy * 1000) : GUNCON_NO_LIGHT_Y;
    return lit;
}
uint16_t guncon_host_buttons(int trigger, int a, int b, int no_light, int offscreen_shot, int *out_no_light) {
    *out_no_light = no_light || offscreen_shot;
    return (uint16_t)(0xFFFF & ~((trigger ? 1 << 13 : 0) | (a ? 1 << 3 : 0) | (b ? 1 << 14 : 0)));
}
void sio_get_pad_rumble(int slot, uint8_t *small, uint8_t *large) { (void)slot; *small = *large = 0; }
void freeze_heartbeat_start(const char *name) { (void)name; }
void debug_server_set_shutdown_callback(void (*callback)(void)) { (void)callback; }
uint8_t *memory_get_ram_ptr(void) { static uint8_t ram[1 << 21]; return ram; }
const uint16_t *gpu_get_vram(void) { static uint16_t vram[1 << 19]; return vram; }
/* RR_CARD=lost: a graphics card that is lost after twenty pictures. As the engine does then, it goes on saying that it gave every point; OpenGL alone
 * says that it is lost, to who asks. Without RR_CARD, no card. */
static int card_scale = 1, cpu_scale = 1, card_pictures;
static unsigned __stdcall card_is_lost(void) { return card_pictures > 20 ? 0x8253u : 0; }        /* GL_GUILTY_CONTEXT_RESET */
void *card_address(const char *name) { return strcmp(name, "glGetGraphicsResetStatus") ? NULL : (void *)card_is_lost; }
void gr_set_backend(int backend) { (void)backend; }
void gr_init(uint16_t *vram) { (void)vram; }
void gr_set_scale(int scale) { card_scale = scale; cpu_scale = 1; }
int gr_scale(void) { return card_scale; }
void gr_set_texture_filter(int filter) { (void)filter; }
int gl_renderer_init_context(struct SDL_Window *window) { return SDL_getenv("RR_CARD") && SDL_GL_CreateContext(window); }
void gl_renderer_shutdown(void) { SDL_GL_DeleteContext(SDL_GL_GetCurrentContext()); }
void gl_renderer_set_swap_interval(int interval) { (void)interval; }
void gl_renderer_set_cpu_auth_dual(int on) { (void)on; }
void gl_renderer_set_dithering(int mode) { (void)mode; }
int gl_renderer_capture_display_hires(uint32_t *out, int pitch, int x, int y, int w, int h) { (void)out; (void)pitch; (void)x; (void)y; ++card_pictures; return w * h * card_scale * card_scale; }
void rr_display_place(int place[7]) { static const int ntsc[7] = {8, 15, 350, 0, 240, 0, 1}; memcpy(place, ntsc, sizeof ntsc); place[3] = rows_cut(); }
void rr_card_opened(void) {}
int rr_card_multisample(int samples) { return samples; }
void rr_card_texture_filter(int mode) { (void)mode; }
int rr_card_picture(uint32_t *out, int pitch, int x, int y, int w, int h, int by) { (void)out; (void)pitch; (void)x; (void)y; ++card_pictures; return w * h * card_scale * card_scale / (by * by); }
void sw_set_faithful_authority(int on) { (void)on; }
void sw_renderer_set_scale(int scale) { cpu_scale = scale; }
int sw_renderer_scale(void) { return cpu_scale; }
void sw_vram_transfer_in(int x, int y, int w, int h, const uint16_t *data) { (void)x; (void)y; (void)w; (void)h; (void)data; }
int sw_render_display_hires(uint32_t *out, int pitch, int x, int y, int w, int h) { (void)out; (void)pitch; (void)x; (void)y; return w * h * cpu_scale * cpu_scale; }
void gte_geometry_correction_set(int on) { (void)on; }
void gpu_texture_correction_set(int on) { (void)on; }
int fntrace_is_game_started(void) { return 1; }
static CPUState processor;
CPUState *debug_cpu_ptr = &processor;
void rr_psxr_restored(void) {}
int cdrom_disc_roster_count(void) { return 0; }
int cdrom_disc_selected(void) { return 0; }
int cdrom_disc_select(int disc) { (void)disc; return 0; }
int boot_state_save_buffer(const CPUState *cpu, uint32_t bios, uint32_t entry, uint8_t **data, size_t *size) { (void)cpu; (void)bios; (void)entry; (void)data; (void)size; return 0; }
int boot_state_save_buffer_raw(const CPUState *cpu, uint32_t bios, uint32_t entry, uint8_t **data, size_t *size) { return boot_state_save_buffer(cpu, bios, entry, data, size); }
int boot_state_check_buffer_any_build(const uint8_t *data, size_t size, uint32_t bios, uint32_t entry, char *why, size_t room) { (void)data; (void)size; (void)bios; (void)entry; (void)why; (void)room; return 0; }
void savestate_configure(const char *folder, uint32_t bios, uint32_t entry, const char *token, uint32_t words) { (void)folder; (void)bios; (void)entry; (void)token; (void)words; }
void savestate_get_integrity(uint32_t *bios, uint32_t *entry) { *bios = *entry = 0; }
int savestate_disc_scope(void) { return 0; }
void savestate_set_disc_scope(int disc) { (void)disc; }
int savestate_slot_path(int slot, char *out, size_t room) { (void)slot; (void)out; (void)room; return 0; }
int savestate_request_checkpoint(savestate_checkpoint_fn take) { (void)take; return 0; }
int savestate_request_load(int slot) { (void)slot; return 0; }
int savestate_pending(void) { return 0; }
int savestate_take_load_completed(void) { return 0; }
bool rr_pack_open(const char *program, const char *folder) { (void)program; (void)folder; return false; }     /* the check names its files */
void memcard_init_slots(const char *folder, const MemcardSlotConfig slots[2]) {
    (void)folder;
    card_lost = getenv("CARD_LOST") && strcmp(slots[0].path, "match.mcr");
    if (card_lost) return;
    FILE *f = slots[0].enabled ? fopen(slots[0].path, "rb") : NULL;
    if (f) { (void)!fread(card, 1, sizeof card, f); fclose(f); }
}
