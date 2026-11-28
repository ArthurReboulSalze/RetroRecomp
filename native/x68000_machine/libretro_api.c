/* Retro-Recomp X68000 MIT host glue: libretro entry points used by our host.
 *
 * Copyright (c) 2026 Retro-Recomp contributors. MIT License (see LICENSE).
 *
 * Independently written from docs/X68000_GLUE_SPEC.md sections 1-6. The
 * libretro.h API header is MIT. No code from libretro.c is used.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glue.h"
#include "winx68k.h"
#include "prop.h"
#include "winui.h"
#include "windraw.h"
#include "dswin.h"
#include "mouse.h"
#include "joystick.h"
#include "timer.h"
#include "dosio.h"
#include "../m68000/m68000.h"
#ifdef RR_X68000_BASE74
#include "memory.h"
#else
#include "../x68k/x68kmemory.h"
#endif
#include "../x68k/adpcm.h"
#include "../x68k/fdd.h"
#include "../x68k/midi.h"
#include "../x68k/sram.h"
#include "../fmgen/fmg_wrap.h"
#include "../x68k/crtc.h"
#include "hardware_clock.h"
#include "colour.h"

#ifdef _WIN32
#define RR_SLASH "\\"
#define RR_SLASH_CHAR '\\'
#else
#define RR_SLASH "/"
#define RR_SLASH_CHAR '/'
#endif

/* ---- Globals named by the machine sources (spec section 7) ---- */
retro_log_printf_t log_cb = NULL;
retro_input_state_t input_state_cb = NULL;
retro_audio_sample_t audio_cb = NULL;
retro_audio_sample_batch_t audio_batch_cb = NULL;
uint32_t libretro_supports_input_bitmasks = 0;
unsigned int total_usec = 0xffffffffu;
struct retro_vfs_interface_info vfs_iface_info;
char base_dir[MAX_PATH];
uint32_t retrow = 800, retroh = 600;

/* The machine renders into an 800x600 buffer (windraw.c ScrBuf) while the
 * CRTC can briefly report larger modes (Metal Sight: 512x1072 for one frame).
 * Present only what exists; the machine's own geometry stays unchanged. */
#define RR_SCREEN_WIDTH 800u
#define RR_SCREEN_HEIGHT 600u
static unsigned presented_width(void) { return retrow < RR_SCREEN_WIDTH ? retrow : RR_SCREEN_WIDTH; }
static unsigned presented_height(void) { return retroh < RR_SCREEN_HEIGHT ? retroh : RR_SCREEN_HEIGHT; }
uint16_t *videoBuffer = NULL;
/* What video_cb receives: the machine's colour word widened to XRGB8888 (colour.h). */
static uint32_t presented_frame[RR_SCREEN_WIDTH * RR_SCREEN_HEIGHT];
static uint32_t colour_table[65536];
static int colour_table_ready;

retro_environment_t rr_glue_environ = NULL;
static retro_video_refresh_t video_cb = NULL;
static retro_input_poll_t input_poll_cb = NULL;

float rr_glue_framerate = 61.46f;
int rr_glue_firstcall = 1;
int rr_glue_cur_drive = 1;
int rr_glue_oldrw = 0, rr_glue_oldrh = 0;
char rr_glue_system_conf[2048];
char rr_glue_browse_conf[2048];

static const float framerates[2][2] = {{61.46f, 55.46f}, {59.94f, 55.5f}};
static int16_t soundbuf[2048];

/* Content: the M3U images and the derived boot arguments. */
static struct {
   unsigned total_images, index;
   bool inserted[2];
   char path[RR_GLUE_MAX_DISKS][MAX_PATH];
} disk;
static bool has_content = false;
static char *boot_argv[3];
static int boot_argc = 0;
static char boot_args[3][MAX_PATH];

/* ---- MIDI output: no frontend MIDI device in this host ---- */
void midi_out_short_msg(size_t msg) { (void)msg; }
void midi_out_long_msg(uint8_t *data, size_t length) { (void)data; (void)length; }
int midi_out_open(void **handle) { (void)handle; return 1; }

/* ---- Core options ---- */

static const char *option(const char *key)
{
   struct retro_variable variable = { key, NULL };
   if (rr_glue_environ && rr_glue_environ(RETRO_ENVIRONMENT_GET_VARIABLE, &variable))
      return variable.value;
   return NULL;
}

static void select_drive_from_option(void)
{
   const char *value = option("px68k_disk_drive");
   if (value)
      rr_glue_cur_drive = strcmp(value, "FDD0") == 0 ? 0 : 1;
}

static int frameskip_value(const char *value)
{
   static const int divisors[] = {2, 3, 4, 5, 6, 8, 16, 32, 60};
   char text[16];
   unsigned i;
   if (!strcmp(value, "Full Frame"))
      return 1;
   if (!strcmp(value, "Auto Frame Skip"))
      return 7;
   for (i = 0; i < sizeof divisors / sizeof divisors[0]; i++) {
      snprintf(text, sizeof text, "1/%d Frame", divisors[i]);
      if (!strcmp(value, text))
         return divisors[i];
   }
   return Config.FrameRate;
}

/* Reads the options in the order the machine expects. Options our host does
 * not provide take the defaults listed in the specification (section 1.3). */
static void update_variables(int running)
{
   const char *value;
   int i;

   if (!running)
      Config.MIDI_SW = 1;
   Config.MIDI_Type = 1;
   for (i = 0; i < 2; i++) {
      if (Config.JOY_TYPE[i] != PAD_2BUTTON) {
         Config.JOY_TYPE[i] = PAD_2BUTTON;
         Joystick_Init();
      }
   }
   if ((value = option("px68k_cpuspeed")) != NULL)
      Config.clockmhz = atoi(value);
   if ((value = option("px68k_ramsize")) != NULL) {
      int megabytes = atoi(value);
      char expected[8];
      snprintf(expected, sizeof expected, "%dMB", megabytes);
      Config.ram_size = (megabytes >= 1 && megabytes <= 12 && !strcmp(value, expected))
         ? megabytes * 1024 * 1024 : 0;
   }
   if (Config.PCM_VOL != 15) {
      Config.PCM_VOL = 15;
      ADPCM_SetVolume((uint8_t)Config.PCM_VOL);
   }
   if (Config.OPM_VOL != 12) {
      Config.OPM_VOL = 12;
      OPM_SetVolume((uint8_t)Config.OPM_VOL);
   }
   select_drive_from_option();
   Config.MenuFontSize = 0;
   Config.joy1_select_mapping = 0;
   if ((value = option("px68k_save_fdd_path")) != NULL)
      Config.save_fdd_path = strcmp(value, "enabled") == 0;
   if ((value = option("px68k_save_hdd_path")) != NULL)
      Config.save_hdd_path = strcmp(value, "enabled") == 0;
   Config.JoyOrMouse = 1;
   Mouse_StartCapture(1);
   Config.VbtnSwap = 0;
   if ((value = option("px68k_no_wait_mode")) != NULL)
      Config.NoWaitMode = strcmp(value, "enabled") == 0;
   if ((value = option("px68k_frameskip")) != NULL)
      Config.FrameRate = (uint8_t)frameskip_value(value);
   if ((value = option("px68k_adjust_frame_rates")) != NULL) {
      int adjusted = strcmp(value, "enabled") == 0;
      if (running)
         CHANGEAV_TIMING |= adjusted != Config.AdjustFrameRates;
      Config.AdjustFrameRates = adjusted;
   }
   if ((value = option("px68k_audio_desync_hack")) != NULL)
      Config.AudioDesyncHack = strcmp(value, "enabled") == 0;
   Debug_Text = Debug_Grp = Debug_Sp = 1;
}

/* ---- Frame time ---- */

static void frame_time(retro_usec_t usec)
{
   total_usec = (unsigned int)((uint64_t)total_usec + (uint64_t)usec);
   if (total_usec == 0xffffffffu)
      total_usec = 0;
}

static void register_frame_time(void)
{
   struct retro_frame_time_callback callback;
   callback.callback = frame_time;
   callback.reference = (retro_usec_t)ceilf(1000000.0f / rr_glue_framerate);
   if (!rr_glue_environ(RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK, &callback))
      total_usec = 0xffffffffu;
   else if (total_usec == 0xffffffffu)
      total_usec = 0;
}

void rr_glue_update_framerate(void)
{
   rr_glue_framerate = framerates[Config.AdjustFrameRates ? 1 : 0][VID_MODE ? 1 : 0];
}

/* ---- Disk control (spec section 4) ---- */

static bool set_eject_state(bool ejected)
{
   select_drive_from_option();
   if (disk.index == disk.total_images)
      return true;
   if (ejected) {
      FDD_EjectFD(rr_glue_cur_drive);
      Config.FDDImage[rr_glue_cur_drive][0] = 0;
   } else {
      strncpy(Config.FDDImage[rr_glue_cur_drive], disk.path[disk.index], MAX_PATH - 1);
      Config.FDDImage[rr_glue_cur_drive][MAX_PATH - 1] = 0;
      FDD_SetFD(rr_glue_cur_drive, Config.FDDImage[rr_glue_cur_drive], 0);
   }
   disk.inserted[rr_glue_cur_drive] = !ejected;
   return true;
}

static bool get_eject_state(void)
{
   select_drive_from_option();
   return !disk.inserted[rr_glue_cur_drive];
}

static unsigned get_image_index(void) { return disk.index; }
static bool set_image_index(unsigned index) { disk.index = index; return true; }
static unsigned get_num_images(void) { return disk.total_images; }

static bool add_image_index(void)
{
   if (disk.total_images >= RR_GLUE_MAX_DISKS)
      return false;
   disk.total_images++;
   return true;
}

static bool replace_image_index(unsigned index, const struct retro_game_info *info)
{
   if (index >= RR_GLUE_MAX_DISKS || !info || !info->path)
      return false;
   strncpy(disk.path[index], info->path, MAX_PATH - 1);
   disk.path[index][MAX_PATH - 1] = 0;
   return true;
}

static void init_disk_control(void)
{
   static struct retro_disk_control_callback callbacks = {
      set_eject_state, get_eject_state, get_image_index, set_image_index,
      get_num_images, replace_image_index, add_image_index
   };
   unsigned version = 0;
   memset(&disk, 0, sizeof disk);
   rr_glue_cur_drive = 1;
   rr_glue_environ(RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION, &version);
   rr_glue_environ(RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE, &callbacks);
}

/* ---- Content (spec 2.4) ---- */

static bool is_absolute(const char *path)
{
#ifdef _WIN32
   if (((path[0] >= 'A' && path[0] <= 'Z') || (path[0] >= 'a' && path[0] <= 'z')) && path[1] == ':')
      return true;
#endif
   return path[0] == RR_SLASH_CHAR;
}

static bool parse_playlist(const char *path)
{
   char line[MAX_PATH];
   FILE *file = fopen(path, "r");
   if (!file)
      return false;
   disk.total_images = 0;
   while (disk.total_images < RR_GLUE_MAX_DISKS && fgets(line, sizeof line, file)) {
      size_t length;
      char *entry = line, *separator;
      if (line[0] == '#')
         continue;
      line[strcspn(line, "\r")] = 0;
      line[strcspn(line, "\n")] = 0;
      if (entry[0] == '"')
         entry++;
      length = strlen(entry);
      if (length && entry[length - 1] == '"')
         entry[--length] = 0;
      if (!length)
         continue;
      separator = strchr(entry, '|');
      if (separator)
         *separator = 0;
      if (is_absolute(entry))
         snprintf(disk.path[disk.total_images], MAX_PATH, "%s", entry);
      else
         snprintf(disk.path[disk.total_images], MAX_PATH, "%s%s%s", base_dir, RR_SLASH, entry);
      disk.total_images++;
   }
   fclose(file);
   if (!disk.total_images)
      return false;

   /* Boot arguments: the program name and the first one or two images. */
   snprintf(boot_args[0], MAX_PATH, "px68k");
   snprintf(boot_args[1], MAX_PATH, "%s", disk.path[0]);
   boot_argc = 2;
   disk.inserted[0] = true;
   /* The player's blank disk (media_session.c) is never inserted at boot. */
   if (disk.total_images >= 2 && !(strlen(disk.path[1]) >= 8 &&
         !strcmp(disk.path[1] + strlen(disk.path[1]) - 8, "user.xdf"))) {
      snprintf(boot_args[2], MAX_PATH, "%s", disk.path[1]);
      boot_argc = 3;
      disk.inserted[1] = true;
   }
   boot_argv[0] = boot_args[0];
   boot_argv[1] = boot_args[1];
   boot_argv[2] = boot_args[2];
   return true;
}

static bool ends_with(const char *text, const char *suffix)
{
   size_t a = strlen(text), b = strlen(suffix);
   return a > 3 && a >= b && !strcmp(text + a - b, suffix);
}

/* ---- Entry points ---- */

void retro_set_environment(retro_environment_t cb)
{
   static const struct retro_controller_description pads[] = {
      { "RetroPad", RETRO_DEVICE_JOYPAD }, { "RetroKeyboard", RETRO_DEVICE_KEYBOARD }
   };
   static const struct retro_controller_info ports[] = {
      { pads, 2 }, { pads, 2 }, { NULL, 0 }
   };
   bool no_game = true;
   unsigned version = 0;
   rr_glue_environ = cb;
   cb(RETRO_ENVIRONMENT_SET_CONTROLLER_INFO, (void *)ports);
   cb(RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME, &no_game);
   cb(RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION, &version);
}

void retro_set_video_refresh(retro_video_refresh_t cb) { video_cb = cb; }
void retro_set_audio_sample(retro_audio_sample_t cb) { audio_cb = cb; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t cb) { audio_batch_cb = cb; }
void retro_set_input_poll(retro_input_poll_t cb) { input_poll_cb = cb; }
void retro_set_input_state(retro_input_state_t cb) { input_state_cb = cb; }

unsigned retro_api_version(void) { return RETRO_API_VERSION; }
unsigned retro_get_region(void) { return RETRO_REGION_NTSC; }
void retro_cheat_reset(void) {}
void retro_cheat_set(unsigned index, bool enabled, const char *code) { (void)index; (void)enabled; (void)code; }
bool retro_load_game_special(unsigned type, const struct retro_game_info *info, size_t count)
{
   (void)type; (void)info; (void)count;
   return false;
}

void retro_get_system_info(struct retro_system_info *info)
{
   memset(info, 0, sizeof *info);
   info->library_name = "PX68K";
   info->library_version = "0.15+0ad84d7058a1";
   info->need_fullpath = true;
   info->valid_extensions = "dim|img|d88|88d|hdm|dup|2hd|xdf|hdf|cmd|m3u";
   info->block_extract = false;
}

void retro_get_system_av_info(struct retro_system_av_info *info)
{
   memset(info, 0, sizeof *info);
   info->geometry.base_width = presented_width();
   info->geometry.base_height = presented_height();
   info->geometry.max_width = 800;
   info->geometry.max_height = 600;
   info->geometry.aspect_ratio = (float)(4 / 3);
   info->timing.fps = (double)rr_glue_framerate;
   info->timing.sample_rate = RR_GLUE_SAMPLE_RATE;
}

void retro_set_controller_port_device(unsigned port, unsigned device)
{
   (void)port; (void)device;  /* Both joystick ports are always polled. */
}

void retro_init(void)
{
   const char *directory = NULL;
   enum retro_pixel_format format = RETRO_PIXEL_FORMAT_XRGB8888;
   struct retro_log_callback logging;

   rr_glue_system_conf[0] = 0;
   rr_glue_browse_conf[0] = 0;
   log_cb = rr_glue_environ(RETRO_ENVIRONMENT_GET_LOG_INTERFACE, &logging) ? logging.log : NULL;

   if (!rr_glue_environ(RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY, &directory) || !directory)
      directory = ".";
   snprintf(rr_glue_system_conf, sizeof rr_glue_system_conf, "%s%skeropi", directory, RR_SLASH);
   directory = NULL;
   if (rr_glue_environ(RETRO_ENVIRONMENT_GET_FILE_BROWSER_START_DIRECTORY, &directory) && directory)
      snprintf(rr_glue_browse_conf, sizeof rr_glue_browse_conf, "%s", directory);

   if (!rr_glue_environ(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &format))
      return;
   if (rr_glue_environ(RETRO_ENVIRONMENT_GET_INPUT_BITMASKS, NULL))
      libretro_supports_input_bitmasks = 1;
   init_disk_control();

   Config.save_fdd_path = 1;
   Config.clockmhz = 10;
   Config.ram_size = 2 * 1024 * 1024;
   Config.JOY_TYPE[0] = Config.JOY_TYPE[1] = PAD_2BUTTON;
   update_variables(0);
   rr_glue_input_reset();
   rr_glue_update_framerate();
   register_frame_time();
}

bool retro_load_game(const struct retro_game_info *info)
{
   char *slash;

   has_content = false;
   base_dir[0] = 0;
   if (info && info->path) {
      has_content = true;
      snprintf(base_dir, sizeof base_dir, "%s", info->path);
      slash = strrchr(base_dir, '/');
      if (!slash)
         slash = strrchr(base_dir, '\\');
      if (slash)
         *slash = 0;
      else
         base_dir[0] = 0;
      if (!(ends_with(info->path, ".m3u") || ends_with(info->path, ".M3U")) ||
          !parse_playlist(info->path))
         return false;
   }
   if (!has_content)
      return false;

   IPL = (uint8_t *)calloc(1, 0x40000);
   MEM = (uint8_t *)calloc(1, 0xc00000);
   FONT = (uint8_t *)calloc(1, 0xc0000);
   if (!IPL || !MEM || !FONT)
      return false;
#ifdef RR_X68000_BASE74
   if (!OPM_Init(4000000, RR_SOUND_RATE))
#else
   if (!OPM_Init(4000000))
#endif
      return false;
   return true;
}

void retro_unload_game(void)
{
   FDD_Cleanup();
   FDD_Init();
   memset(Config.FDDImage, 0, sizeof Config.FDDImage);
   memset(Config.HDImage, 0, sizeof Config.HDImage);
   rr_glue_firstcall = 1;
   boot_argc = 0;
}

void retro_deinit(void)
{
#ifndef RR_X68000_BASE74
   SRAM_UpdateBoot();
#endif
   OPM_Cleanup();
   Joystick_Cleanup();
   SRAM_Cleanup();
   FDD_Cleanup();
   MIDI_Cleanup();
   free(IPL);
   free(MEM);
   free(FONT);
   IPL = MEM = FONT = NULL;
   WinDraw_Cleanup();
   SaveConfig();
   libretro_supports_input_bitmasks = 0;
}

void retro_reset(void)
{
   WinX68k_Reset();
   if (Config.MIDI_SW && Config.MIDI_Reset)
      MIDI_Reset();
}

static void announce_av_changes(void)
{
   if (!CHANGEAV && !CHANGEAV_TIMING)
      return;
   if (CHANGEAV_TIMING) {
      struct retro_system_av_info av;
      retro_get_system_av_info(&av);
      rr_glue_update_framerate();
      av.timing.fps = (double)rr_glue_framerate;
      rr_glue_environ(RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO, &av);
      register_frame_time();
      CHANGEAV_TIMING = 0;
      CHANGEAV = 0;
   }
   if (CHANGEAV) {
      struct retro_game_geometry geometry;
      memset(&geometry, 0, sizeof geometry);
      geometry.base_width = presented_width();
      geometry.base_height = presented_height();
      geometry.aspect_ratio = (float)(4 / 3);
      rr_glue_environ(RETRO_ENVIRONMENT_SET_GEOMETRY, &geometry);
      CHANGEAV = 0;
   }
}

static void deliver_audio(void)
{
   int pairs = audio_samples_avail();
   if (pairs < 0 || pairs > 1024) {
      rr_x68k_hardware_audio_error();
      pairs = 0;
   }
   if (pairs)
      raudio_callback(soundbuf, NULL, pairs * 4);
   rr_x68k_hardware_audio((unsigned)pairs);
   audio_batch_cb(soundbuf, (size_t)pairs);
}

/* The machine's picture in the colours the player receives, the first `height` rows of `width` pixels. */
static const void *convert_frame(unsigned width, unsigned height)
{
   unsigned x, y;
   if (!colour_table_ready) {
      rr_x68k_colour_table(colour_table);
      colour_table_ready = 1;
   }
   if (videoBuffer) {
      for (y = 0; y < height; ++y) {
         const uint16_t *in = videoBuffer + (size_t)y * RR_SCREEN_WIDTH;
         uint32_t *out = presented_frame + (size_t)y * RR_SCREEN_WIDTH;
         for (x = 0; x < width; ++x)
            out[x] = colour_table[in[x]];
      }
   }
   return presented_frame;
}

/* The whole working buffer, for the host to redraw the picture after it has loaded a saved state (the buffer is part of the state). */
const void *rr_glue_converted_frame(void)
{
   return convert_frame(RR_SCREEN_WIDTH, RR_SCREEN_HEIGHT);
}

/* Whether the host reads the picture of this frame (libretro's "video enabled" bit). A host that does not answer wants it. */
static int video_wanted(void)
{
   int mask = 3;
   if (rr_glue_environ && rr_glue_environ(RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE, &mask))
      return mask & 1;
   return 1;
}

/* A host that reads nothing (a headless run with no trace, report or capture) is handed the last converted picture again: the
 * conversion of up to 800 x 600 pixels is not made for nobody. The machine's own buffer, its state and its sound are not touched. */
static void present_frame(void)
{
   const unsigned width = presented_width(), height = presented_height();
   video_cb(video_wanted() ? convert_frame(width, height) : presented_frame, width, height, RR_SCREEN_WIDTH * sizeof(uint32_t));
}

void retro_run(void)
{
   if (rr_glue_firstcall) {
      if (has_content)
         rr_glue_boot(boot_argc, boot_argv);
      rr_glue_firstcall = 0;
      update_variables(0);
      return;
   }
   announce_av_changes();
   input_poll_cb();
#ifdef RR_X68000_BASE74
   {
      /* The 2014 CRTC does not track the 15/31 kHz mode for the frame rate. */
      int mode = (CRTC_Regs[0x29] & 0x10) ? 1 : 0;
      if (mode != VID_MODE) {
         VID_MODE = mode;
         CHANGEAV_TIMING = 1;
         announce_av_changes();
      }
   }
#else
   FDD_IsReading = 0;
#endif
   if (Config.AudioDesyncHack || Config.NoWaitMode || Timer_GetCount()) {
      Joystick_Update(0, -1, 0);
      Joystick_Update(0, -1, 1);
      rr_glue_exec_frame();
   }
   rr_glue_mouse_frame();
   rr_glue_keyboard_frame();
   deliver_audio();
   present_frame();
}

void *retro_get_memory_data(unsigned id)
{
   return id == RETRO_MEMORY_SYSTEM_RAM ? MEM : NULL;
}

size_t retro_get_memory_size(unsigned id)
{
   return id == RETRO_MEMORY_SYSTEM_RAM ? 0xc00000 : 0;
}

/* retro_serialize_size/serialize/unserialize: state/snapshot.c (RRX68MS1). */

/* ---- Multiplayer session (Retro-Recomp, MIT) ----
 * In a session every seat plays the export's original disks from memory (base74/fileio.c), with a fresh SRAM and the
 * session's clock, and nothing reaches the host's files. The drives are kept in the session snapshot as journals: the
 * blocks where a drive differs from the image it loaded (its "shadow", read again through the unused fourth drive). */
#include "state/rr_state.h"
unsigned char *rr_dim_image(int drive);
size_t rr_dim_capacity(void);
int rr_dim_shadow(const char *path, unsigned char *out);
unsigned char *rr_xdf_image(int drive);
size_t rr_xdf_capacity(void);
int rr_xdf_shadow(const char *path, unsigned char *out);
int rr_x68k_session_media_add(unsigned index, const char *path, const uint8_t *original, size_t size);
int rr_x68k_session_media_on(void);
unsigned rr_x68k_session_opens(void);
void rr_x68k_session_restoring(int on);
void rr_x68k_session_images(RRState *s, size_t *bytes);

#define SESSION_DRIVES 2
#define SESSION_BLOCK 1024u
#define SESSION_BITMAP 256u                  /* 2048 blocks: covers the DIM and XDF capacities */
static unsigned char *session_shadow[SESSION_DRIVES];
static int session_shadow_index[SESSION_DRIVES] = {-1, -1};
static unsigned session_shadow_opens[SESSION_DRIVES];

void rr_x68k_boot(void);

/* The player's own copy of a disk of the set (the host's save image is made from these); NULL past the last one. */
const char *rr_x68k_disk_path(unsigned index)
{
   return index < disk.total_images ? disk.path[index] : NULL;
}

/* The SRAM as the machine holds it (16 KiB, in memory order): the host's save image carries it to every seat. */
void rr_x68k_sram_copy(uint8_t *out)
{
   rr_x68k_boot();
   memcpy(out, SRAM, sizeof SRAM);
}

size_t rr_dim_flush(int drive, unsigned char *out, size_t capacity);
size_t rr_xdf_flush(int drive, unsigned char *out, size_t capacity);
const uint8_t *rr_x68k_session_image(unsigned index, size_t *size);
static int drive_index(int drive);

/* Disk `index` as the player's file would hold it now: a drive's image as its eject writes it back, otherwise the session's
 * image of it. 0: not a session disk, or too small a buffer. */
size_t rr_x68k_disk_final(unsigned index, unsigned char *out, size_t capacity)
{
   const uint8_t *bytes;
   size_t size;
   int drive;
   for (drive = 0; drive < 2; drive++)
      if (drive_index(drive) == (int)index)
         return rr_dim_image(drive) ? rr_dim_flush(drive, out, capacity) : rr_xdf_flush(drive, out, capacity);
   bytes = rr_x68k_session_image(index, &size);
   if (!bytes || size > capacity)
      return 0;
   memcpy(out, bytes, size);
   return size;
}

/* The SRAM in its file's order (sram.c swaps each pair of bytes when it writes sram.dat). */
void rr_x68k_sram_file_bytes(uint8_t *out)
{
   size_t i;
   for (i = 0; i < sizeof SRAM; i += 2) { out[i] = SRAM[i + 1]; out[i + 1] = SRAM[i]; }
}

/* The file name of a disk of the set (the payload keeps the originals under media/<name>); NULL past the last one. */
const char *rr_x68k_disk_name(unsigned index)
{
   const char *slash, *back;
   if (index >= disk.total_images)
      return NULL;
   slash = strrchr(disk.path[index], '/');
   back = strrchr(disk.path[index], '\\');
   if (back && (!slash || back > slash)) slash = back;
   return slash ? slash + 1 : disk.path[index];
}

int rr_x68k_session_disk(unsigned index, const uint8_t *original, size_t size)
{
   return index < disk.total_images && rr_x68k_session_media_add(index, disk.path[index], original, size);
}

static int drive_index(int drive)
{
   unsigned i;
   if (!disk.inserted[drive] || !Config.FDDImage[drive][0])
      return -1;
   for (i = 0; i < disk.total_images; i++)
      if (!strcmp(Config.FDDImage[drive], disk.path[i]))
         return (int)i;
   return -2;                                   /* a file outside the set: not allowed in a session */
}

static unsigned char *drive_image(int drive, size_t *capacity)
{
   unsigned char *image = rr_dim_image(drive);
   if (image) { *capacity = rr_dim_capacity(); return image; }
   image = rr_xdf_image(drive);
   *capacity = image ? rr_xdf_capacity() : 0;
   return image;
}

/* The image the drive loaded, read again from the session's media; kept until a file opens again. */
static int drive_shadow(int drive, int index, int force)
{
   int ok;
   if (!force && session_shadow_index[drive] == index && session_shadow_opens[drive] == rr_x68k_session_opens())
      return 1;
   if (!session_shadow[drive] && !(session_shadow[drive] = (unsigned char *)malloc(SESSION_BITMAP * 8u * SESSION_BLOCK)))
      return 0;
   session_shadow_index[drive] = -1;
   rr_x68k_session_restoring(1);
   ok = rr_dim_image(drive) ? rr_dim_shadow(disk.path[index], session_shadow[drive])
                            : rr_xdf_shadow(disk.path[index], session_shadow[drive]);
   rr_x68k_session_restoring(0);
   if (!ok)
      return 0;
   session_shadow_index[drive] = index;
   session_shadow_opens[drive] = rr_x68k_session_opens();
   return 1;
}

static void insert_drive(int drive, int index)
{
   rr_x68k_session_restoring(1);                /* the drive's bytes come from the snapshot, not from a write-back */
   FDD_EjectFD(drive);
   rr_x68k_session_restoring(0);
   Config.FDDImage[drive][0] = 0;
   disk.inserted[drive] = false;
   if (index >= 0) {
      snprintf(Config.FDDImage[drive], MAX_PATH, "%s", disk.path[index]);
      FDD_SetFD(drive, Config.FDDImage[drive], 0);
      disk.inserted[drive] = true;
   }
}

/* The session snapshot's disks (first section): the set's journals, the disk control, then each drive's image index
 * and journal. The layout is fixed apart from the journal blocks (*bytes counts them), so the bound can be measured
 * before the session starts, when only the measure (no buffer) is allowed. */
void rr_x68k_session_disks(RRState *s, size_t *bytes)
{
   const int measuring = !s->loading && !s->data;
   uint32_t index = disk.index;
   int drive;
   if (!rr_x68k_session_media_on() && !measuring) { rr_state_fail(s, "not a session"); return; }
   if (!measuring && drive_index(0) >= 0 && drive_index(0) == drive_index(1)) {
      rr_state_fail(s, "the same disk in both drives");   /* an eject of one would change the other's image */
      return;
   }
   rr_x68k_session_images(s, bytes);
   rr_state_u32(s, &index);
   if (s->loading && !s->error) {
      if (index > disk.total_images) { rr_state_fail(s, "disk index outside the set"); return; }
      disk.index = index;
   }
   for (drive = 0; drive < SESSION_DRIVES && !s->error; drive++) {
      uint8_t dirty[SESSION_BITMAP];
      int32_t target = drive_index(drive);
      size_t capacity = 0, block, count = 0;
      unsigned char *image = NULL;
      if (target == -2 && !measuring) { rr_state_fail(s, "a drive holds a disk outside the set"); return; }
      rr_state_i32(s, &target);
      if (s->error) return;
      if (s->loading) {
         if (target < -1 || target >= (int32_t)disk.total_images) { rr_state_fail(s, "drive image outside the set"); return; }
         if (target != drive_index(drive)) insert_drive(drive, target);
      }
      memset(dirty, 0, sizeof dirty);
      if (target >= 0 && !measuring) {
         image = drive_image(drive, &capacity);
         if (!image || !drive_shadow(drive, target, s->loading)) { rr_state_fail(s, "a session drive could not be read"); return; }
         count = (capacity + SESSION_BLOCK - 1) / SESSION_BLOCK;
         if (!s->loading)
            for (block = 0; block < count; block++) {
               size_t at = block * SESSION_BLOCK, n = capacity - at < SESSION_BLOCK ? capacity - at : SESSION_BLOCK;
               if (memcmp(image + at, session_shadow[drive] + at, n)) dirty[block >> 3] |= (uint8_t)(1u << (block & 7));
            }
      }
      rr_state_bytes(s, dirty, sizeof dirty);
      if (s->error || !image) continue;
      if (s->loading) memcpy(image, session_shadow[drive], capacity);
      for (block = 0; block < count && !s->error; block++)
         if ((dirty[block >> 3] >> (block & 7)) & 1) {
            size_t at = block * SESSION_BLOCK, n = capacity - at < SESSION_BLOCK ? capacity - at : SESSION_BLOCK;
            rr_state_bytes(s, image + at, n);
            if (bytes) *bytes += n;
         }
   }
}

/* The machine boots on its first retro_run; a session needs it booted before its first frame (to measure and take the
 * snapshot), so the kit's first snap_bound boots it here. */
void rr_x68k_boot(void)
{
   if (!rr_glue_firstcall)
      return;
   if (has_content)
      rr_glue_boot(boot_argc, boot_argv);
   rr_glue_firstcall = 0;
   update_variables(0);
}

/* The session starts (RrhkMachine.session_begin): the machine boots on the session's media if it has not booted yet,
 * or its drives are filled again from them; SRAM is the host's (its save image) or empty (the IPL formats it as on a
 * first boot), and the
 * peripheral clock, which sets the RTC from 1 January 2000, starts at zero. */
int rr_x68k_session_start(const uint8_t *sram)
{
   uint64_t zero[8] = {0};
   int drive;
   if (!rr_x68k_session_media_on())
      return 0;
   if (rr_glue_firstcall) {
      rr_x68k_boot();
   } else {
      for (drive = 0; drive < SESSION_DRIVES; drive++) {
         int index = drive_index(drive);
         if (index == -2) return 0;
         if (index >= 0) insert_drive(drive, index);
      }
      WinX68k_Reset();
   }
   for (drive = 0; drive < SESSION_DRIVES; drive++)
      if (drive_index(drive) == -2) return 0;
   if (sram) memcpy(SRAM, sram, sizeof SRAM);       /* the host's SRAM */
   else memset(SRAM, 0, sizeof SRAM);               /* no save: a fresh SRAM */
   rr_x68k_hardware_restore(zero);
   return 1;
}
