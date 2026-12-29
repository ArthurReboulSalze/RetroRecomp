/* Retro-Recomp Amiga player: the windowed game (host kit) and the headless runs the conversion validates with. Original
 * Retro-Recomp code, MIT.
 *
 * One executable for both: an exported game embeds its install (the slave and its data files, as resources) and the native
 * steps; the reference build of a conversion reads an extracted install (`--install DIR`) and runs every instruction on
 * Moira's interpreter. Headless runs write one trace line per frame (the evidence the conversion compares), a JSON report,
 * the observed RAM instructions and the resload log; inputs come from a bounded event file keyed on the machine's frame. */
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "amiga_session.h"
#include "platform_io.h"
#include "amiga_two_cores.h"
#ifdef _WIN32
#include <windows.h>
#endif
#ifdef RR_AMIGA_LINKED
#include "embedded_resources.h"
#include "amiga_payload.h"
#endif
#ifndef RR_AMIGA_STATE_ABI
#define RR_AMIGA_STATE_ABI "amiga-development"
#endif
#ifndef RR_AMIGA_SOURCE_IDENTITY
#define RR_AMIGA_SOURCE_IDENTITY "development"
#endif
/* The display window the conversion measured on its reference routes (amiga_payload.h); none: the standard one. */
#ifndef RR_AMIGA_VIEW_X
#define RR_AMIGA_VIEW_X 0
#define RR_AMIGA_VIEW_Y 0
#define RR_AMIGA_VIEW_W 0
#define RR_AMIGA_VIEW_H 0
#endif
/* A game the conversion lists as needing the normal CPU speed (amiga_conversion.CPU_STOCK_ONLY, reviewed data by SHA-256). */
#ifndef RR_AMIGA_CPU_STOCK_ONLY
#define RR_AMIGA_CPU_STOCK_ONLY 0
#endif
/* 1: a CD32 install (the conversion decides, amiga_conversion.cd32_pad): CD32 pads in both ports and the CD32 table of controls. */
#ifndef RR_AMIGA_CD32_PAD
#define RR_AMIGA_CD32_PAD 0
#endif
/* The quick state's file in the game's folder: the Amiga 500's second core has a name of its own, so that neither writes over the other's. */
#ifndef RR_AMIGA_STATE_FILE
#define RR_AMIGA_STATE_FILE "quick.rrstate"
#define RR_AMIGA_OTHER_STATE_FILE "quick-rr-chips.rrstate"     /* the second core's (native/amiga_chips/session/CMakeLists.txt) */
#endif

#define PATH_CAP 2048
#define MAX_FRAMES 360000u
#define MAX_EVENTS 4096u

/* ---- what rrhk_computer.inc and the adapter read ---- */
static bool guest_keyboard, mouse_grab, mouse_game, input_focus = true, fast_forward, want_swap, want_eject;
static int loading_holdoff, swap_drive, swap_direction;
static bool interpreter_only;                       /* --reference-cpu: every instruction runs on the interpreter (the window says so) */
static int port1_option = -1;                       /* --port1: port 1's mode for this run, not saved (-1: the player's saved choice) */
static char port1_config[PATH_CAP];                 /* the player's choice for port 1, kept per game (rrhk_amiga.inc) */
static int cpu_option;                              /* --cpu-factor: the CPU speed for this run, not saved (0: the player's saved choice) */
static char cpu_config[PATH_CAP];                   /* the player's CPU speed, kept per game (rrhk_amiga.inc) */
static bool cpu_stock_only;                         /* the conversion lists this game as needing the normal speed */
static bool cd32_pad = RR_AMIGA_CD32_PAD != 0;      /* CD32 pads (seven buttons) instead of joysticks; --cd32-pad for a development build */
static int cpu_mhz = 7;                             /* the model's own CPU clock, for the row: 7 (68000) or 14 (68EC020) */
static const Uint8 *keys;
static int mouse_dx, mouse_dy;
static Uint32 mouse_buttons;
static unsigned width = 320, height = 256;          /* the shown display window, lores pixels x lines (a_view_place) */
static double aspect_ratio = 4.0 / 3.0;
static char player_config[PATH_CAP], state_slot[PATH_CAP];
static RrAmigaSession *session;
static unsigned frame_limit, frame_number;
static bool quit_requested, restart_requested, failed;
static int ntsc_run;
#define RR_AMIGA_NTSC_RUN ntsc_run

static void fail(const char *message) {
   if (!failed) fprintf(stderr, "%s\n", message ? message : "failed");
   failed = true;
}

#ifdef RR_AMIGA_LINKED
#include "runtime_feedback.h"
/* An exported game keeps the player's own record (native/runtime_feedback.c, F12): what ran on the interpreter, for the next conversion. */
static void record_note(uint32_t pc, const uint8_t *bytes, unsigned size) { rr_feedback_note(RR_FB_AMIGA, pc, 0, bytes, size); }
#else
/* The development player records nothing. */
void rr_feedback_start(int gameplay) { (void)gameplay; }
int rr_feedback_enabled(void) { return 0; }
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "Fallback hints unavailable"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#endif
#if !defined(_WIN32) && !defined(RR_AMIGA_LINKED)
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

#include "hostkit/adapters/rrhk_amiga.inc"

/* ---- the install: embedded (an exported game) or extracted by the conversion (--install DIR) ---- */
static uint8_t *read_file(const char *path, uint32_t *size) {
   wchar_t wide[PATH_CAP];
   FILE *f;
   long n;
   uint8_t *data;
   if (!rr_from_utf8(path, wide, PATH_CAP) || !(f = rr_fopen(wide, L"rb"))) return NULL;
   if (fseek(f, 0, SEEK_END) || (n = ftell(f)) < 0 || n > (64L << 20) || fseek(f, 0, SEEK_SET)) { fclose(f); return NULL; }
   data = (uint8_t *)malloc((size_t)n + 1);
   if (data && fread(data, 1, (size_t)n, f) != (size_t)n) { free(data); data = NULL; }
   fclose(f);
   *size = (uint32_t)n;
   return data;
}

/* install.txt of an extracted install: "slave <file>" (or a "disk <file>" line for each disk of a floppy game, in order, and "start <n>", the one in df0 at the start, from 0), "ntsc 0|1", "model 500|1200" (500 when absent), then "file <name>\t<file>" lines
   (files relative to DIR). */
static bool load_install(const char *dir, RrAmigaGame *game, RrAmigaFile **files) {
   char path[PATH_CAP], line[PATH_CAP * 2];
   wchar_t wide[PATH_CAP];
   FILE *f;
   unsigned count = 0, capacity = 0;
   snprintf(path, sizeof path, "%s/install.txt", dir);
   if (!rr_from_utf8(path, wide, PATH_CAP) || !(f = rr_fopen(wide, L"rb"))) return false;
   while (fgets(line, sizeof line, f)) {
      char *end = line + strlen(line);
      while (end > line && (end[-1] == '\n' || end[-1] == '\r')) *--end = 0;
      if (!strncmp(line, "slave ", 6)) {
         snprintf(path, sizeof path, "%s/%s", dir, line + 6);
         game->slave = read_file(path, &game->slave_size);
         if (!game->slave) { fclose(f); return false; }
      } else if (!strncmp(line, "ntsc ", 5)) {
         game->ntsc = atoi(line + 5) != 0;
      } else if (!strncmp(line, "model ", 6)) {          /* "model 500" (the default) or "model 1200" */
         int model = atoi(line + 6);
         if (model != 500 && model != 1200) { fclose(f); return false; }
         game->model = model == 1200 ? RR_AMIGA_MODEL_A1200 : RR_AMIGA_MODEL_A500;
      } else if (!strncmp(line, "custom ", 7)) {        /* "custom N VALUE": CUSTOMn from the install's icon */
         unsigned k = 0, value = 0;
         if (sscanf(line + 7, "%u %u", &k, &value) != 2 || k < 1 || k > 5) { fclose(f); return false; }
         game->custom[k - 1] = value;
      } else if (!strncmp(line, "kickstart ", 10)) {   /* the player's Kickstart, normalised by the converter (its own work folder) */
         snprintf(path, sizeof path, "%s/%s", dir, line + 10);
         game->kickstart = read_file(path, &game->kickstart_size);
         if (!game->kickstart) { fclose(f); return false; }
      } else if (!strncmp(line, "disk ", 5)) {         /* a floppy game: its disks, as sectors (no slave then) */
         RrAmigaDisk *disk = &game->disks[game->disk_count];
         if (game->disk_count == RR_AMIGA_MAX_DISKS) { fclose(f); return false; }
         snprintf(path, sizeof path, "%s/%s", dir, line + 5);
         if (!(disk->data = read_file(path, &disk->size))) { fclose(f); return false; }
         game->disk_count++;
      } else if (!strncmp(line, "cue ", 4)) {          /* how the game asks for a disk: "loop" or "picture", the value (hexadecimal), the disk, fire */
         char kind[16];
         unsigned long long value;
         RrAmigaDiskCue *cue = &game->disk_cues[game->disk_cue_count];
         if (game->disk_cue_count == RR_AMIGA_MAX_DISK_CUES || sscanf(line + 4, "%15s %llx %u %d", kind, &value, &cue->disk, &cue->press) != 4) { fclose(f); return false; }
         cue->picture = !strcmp(kind, "picture");
         cue->value = value;
         game->disk_cue_count++;
      } else if (!strncmp(line, "start ", 6)) {
         game->start_disk = (unsigned)atoi(line + 6);
      } else if (!strncmp(line, "file ", 5)) {
         char *tab = strchr(line + 5, '\t');
         RrAmigaFile *grown;
         if (!tab) { fclose(f); return false; }
         *tab = 0;
         if (count == capacity) {
            capacity = capacity ? capacity * 2 : 64;
            grown = (RrAmigaFile *)realloc(*files, capacity * sizeof **files);
            if (!grown) { fclose(f); return false; }
            *files = grown;
         }
         snprintf(path, sizeof path, "%s/%s", dir, tab + 1);
         (*files)[count].data = read_file(path, &(*files)[count].size);
         (*files)[count].name = strdup(line + 5);
         if (!(*files)[count].data || !(*files)[count].name) { fclose(f); return false; }
         count++;
      }
   }
   fclose(f);
   game->files = *files;
   game->file_count = count;
   return (game->slave != NULL) != (game->disk_count != 0);
}

#ifdef RR_AMIGA_LINKED
static bool embedded_install(RrAmigaGame *game, RrAmigaFile **files) {
   size_t size, n;
#ifdef RR_AMIGA_DISK_RESOURCE
   for (n = 0; n < RR_AMIGA_DISK_COUNT; n++) {
      game->disks[n].data = (const uint8_t *)rr_resource(RR_AMIGA_DISK_RESOURCE + n, &size);
      game->disks[n].size = (uint32_t)size;
      if (!game->disks[n].data || !size) return false;
   }
   game->disk_count = RR_AMIGA_DISK_COUNT;
   game->start_disk = RR_AMIGA_DISK_START;
#ifdef RR_AMIGA_DISK_CUES
   {
      static const RrAmigaDiskCue cues[] = RR_AMIGA_DISK_CUES;
      for (n = 0; n < sizeof cues / sizeof *cues && n < RR_AMIGA_MAX_DISK_CUES; n++) game->disk_cues[game->disk_cue_count++] = cues[n];
   }
#endif
#else
   game->slave = (const uint8_t *)rr_resource(RR_AMIGA_SLAVE_RESOURCE, &size);
   game->slave_size = (uint32_t)size;
   if (!game->slave || !size) return false;
#endif
   *files = (RrAmigaFile *)calloc(RR_AMIGA_FILE_COUNT ? RR_AMIGA_FILE_COUNT : 1, sizeof **files);
   if (!*files) return false;
   for (n = 0; n < RR_AMIGA_FILE_COUNT; n++) {
      (*files)[n].name = rr_amiga_files[n].name;
      (*files)[n].data = (const uint8_t *)rr_resource(rr_amiga_files[n].resource, &size);
      (*files)[n].size = (uint32_t)size;
      if (!(*files)[n].data && size) return false;
   }
   game->files = *files;
   game->file_count = RR_AMIGA_FILE_COUNT;
   game->ntsc = RR_AMIGA_NTSC;
#ifdef RR_AMIGA_MODEL
   game->model = RR_AMIGA_MODEL;
#endif
#ifdef RR_AMIGA_CUSTOM
   {
      static const uint32_t custom[5] = RR_AMIGA_CUSTOM;
      memcpy(game->custom, custom, sizeof custom);
   }
#endif
#ifdef RR_AMIGA_KICKSTART_RESOURCE
   /* The player's own Kickstart, built into the player's own export (decision D1, 6 Nov 2026), as the X68000 does its IPL. */
   game->kickstart = (const uint8_t *)rr_resource(RR_AMIGA_KICKSTART_RESOURCE, &size);
   game->kickstart_size = (uint32_t)size;
   if (!game->kickstart || !size) return false;
#endif
   return true;
}
#endif

/* Makes every folder of `path` (UTF-8). */
static bool make_dirs(const char *path) {
   char part[PATH_CAP];
   wchar_t wide[PATH_CAP];
   size_t n, len = strlen(path);
   if (len >= PATH_CAP) return false;
   for (n = 1; n <= len; n++) {
      if (n < len && path[n] != '/' && path[n] != '\\') continue;
      memcpy(part, path, n); part[n] = 0;
      if (n == 2 && part[1] == ':') continue;
      if (!rr_from_utf8(part, wide, PATH_CAP) || !rr_mkdir(wide)) return false;
   }
   return true;
}

/* ---- headless runs: the input events, the trace, the report ---- */
typedef struct { unsigned begin, end; char kind; int code, value; } Event;
static Event events[MAX_EVENTS];
static unsigned event_count;

/* "begin end kind code value" per line: kind joy (code = bit 0..5: the joystick of port 2), joy2 (the same bits for the joystick of
 * port 1, the second player's, which takes the port from the mouse when it is used), mouse (code 0 dx, 1 dy: value per frame; 2 left,
 * 3 right), key (code = Amiga raw key 0..127), disk (code = the disk that goes in df0 at `begin`, from 0); frames are the machine's own (absolute, so that a resumed state sees the same inputs). */
static bool load_events(const char *path) {
   wchar_t wide[PATH_CAP];
   FILE *f;
   char kind[8];
   unsigned begin, end;
   int code, value, fields;
   if (!rr_from_utf8(path, wide, PATH_CAP) || !(f = rr_fopen(wide, L"rb"))) return false;
   while ((fields = fscanf(f, "%u %u %7s %d %d", &begin, &end, kind, &code, &value)) == 5) {
      Event *e = &events[event_count];
      if (event_count >= MAX_EVENTS || begin >= end || end > MAX_FRAMES) { fclose(f); return false; }
      e->begin = begin; e->end = end; e->code = code; e->value = value;
      /* joy, joy2: the bit of RR_AMIGA_JOY_* (0 to 5 a joystick's, 6 to 10 a CD32 pad's other buttons). */
      if (!strcmp(kind, "joy") && code >= 0 && code < 11) e->kind = 'j';
      else if (!strcmp(kind, "joy2") && code >= 0 && code < 11) e->kind = '2';
      else if (!strcmp(kind, "mouse") && code >= 0 && code < 4) e->kind = 'm';
      else if (!strcmp(kind, "key") && code >= 0 && code < 128) e->kind = 'k';
      else if (!strcmp(kind, "disk") && code >= 0 && code < RR_AMIGA_MAX_DISKS) e->kind = 'd';
      else { fclose(f); return false; }
      event_count++;
   }
   fclose(f);
   return fields == EOF;
}

static void scripted_inputs(uint64_t frame) {
   unsigned bits = 0, bits2 = 0, n;
   int dx = 0, dy = 0, left = 0, right = 0;
   uint8_t held[128];
   memset(held, 0, sizeof held);
   for (n = 0; n < event_count; n++) {
      const Event *e = &events[n];
      if (frame < e->begin || frame >= e->end) continue;
      if (e->kind == 'j') bits |= 1u << e->code;
      else if (e->kind == '2') bits2 |= 1u << e->code;
      else if (e->kind == 'k') held[e->code] = 1;
      else if (e->kind == 'd') { if (frame == e->begin) rr_amiga_insert_disk(session, (unsigned)e->code); }
      else if (e->code == 0) dx += e->value;
      else if (e->code == 1) dy += e->value;
      else if (e->code == 2) left = 1;
      else right = 1;
   }
   rr_amiga_joystick(session, bits);
   rr_amiga_joystick2(session, bits2);     /* before the mouse: a mouse used in the same frame keeps the port */
   rr_amiga_mouse(session, dx, dy, left, right);
   rr_amiga_keys(session, held);
}

/* `i`: the frame's evidence, hashes included (rr_amiga_frame_info), taken once after the frame by run_headless. */
static void write_trace_line(FILE *trace, const RrAmigaFrameInfo *i) {
   int r;
   fprintf(trace, "%llu\t%016llx\t%016llx\t%016llx\t%06x\t%04x", (unsigned long long)i->frame, (unsigned long long)i->video,
           (unsigned long long)i->pcm, (unsigned long long)i->ram, i->pc, i->sr);
   for (r = 0; r < 8; r++) fprintf(trace, "\t%08x", i->d[r]);
   for (r = 0; r < 8; r++) fprintf(trace, "\t%08x", i->a[r]);
   fputc('\n', trace);
}

static bool write_capture(const char *path) {
   int w, h, x, y;
   const uint32_t *px = rr_amiga_picture(session, &w, &h);
   wchar_t wide[PATH_CAP];
   FILE *f;
   if (!rr_from_utf8(path, wide, PATH_CAP) || !(f = rr_fopen(wide, L"wb"))) return false;
   fprintf(f, "P6\n%d %d\n255\n", w, h);
   for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
      uint32_t c = px[(size_t)y * RR_AMIGA_PICTURE_WIDTH + x];
      unsigned char rgb[3] = {(unsigned char)(c >> 16), (unsigned char)(c >> 8), (unsigned char)c};
      fwrite(rgb, 1, 3, f);
   }
   return fclose(f) == 0;
}

/* The columns a picture draws in, first and one past the last: those that differ from the border's colour on their line. The border is
 * read at the edge of the picture that no window reached (the right one unless a window did). Every SHOWN_EVERY frames of a headless
 * run, for the conversion, which places the shown window on them (amiga_conversion.display_window). */
#define SHOWN_EVERY 50
#define SHOWN_MAX 400
static int shown[SHOWN_MAX][2];
static unsigned shown_count;
static void note_shown(void) {
   int w, h, x, y, vx, vy, vw, vh, first, last = -1, side;
   const uint32_t *px = rr_amiga_picture(session, &w, &h);
   if (shown_count == SHOWN_MAX || !rr_amiga_viewport(session, &vx, &vy, &vw, &vh)) return;
   first = w; side = vx + vw < w ? w - 1 : 0;
   for (y = 0; y < h; y++, px += RR_AMIGA_PICTURE_WIDTH) {
      for (x = 0; x < first; x++) if (px[x] != px[side]) { first = x; break; }
      for (x = w - 1; x > last; x--) if (px[x] != px[side]) { last = x; break; }
   }
   if (last < 0) return;
   shown[shown_count][0] = first; shown[shown_count++][1] = last + 1;
}

static FILE *open_utf8(const char *path, const wchar_t *mode) {
   wchar_t wide[PATH_CAP];
   return rr_from_utf8(path, wide, PATH_CAP) ? rr_fopen(wide, mode) : NULL;
}

static const char *memory_path;   /* --memory-image: where a headless run leaves its memory, for the conversion's sweep */
static unsigned capture_every;    /* --capture-every N: a picture every N frames, at the --capture path plus .<frame>.ppm (tools/amiga_route_captures.py) */

/* --rollback-check N (a developer check of the multiplayer session's in-process snapshot on this game, never run by a conversion): a
 * snapshot after every frame into a ring of ROLLBACK_DEPTH + 1, and every N frames the state of ROLLBACK_DEPTH frames back is loaded
 * and those frames run again with their inputs, as the rollback tier does: each must give what it gave the first time (registers,
 * RAM, picture, sound). The first difference stops the run with its frame. */
#define ROLLBACK_DEPTH 5
static unsigned rollback_every;
static uint8_t *rollback_ring[ROLLBACK_DEPTH + 1];
static size_t rollback_size[ROLLBACK_DEPTH + 1], rollback_bound;
static RrAmigaFrameInfo rollback_info[ROLLBACK_DEPTH + 1];

static bool same_frame(const RrAmigaFrameInfo *a, const RrAmigaFrameInfo *b) {
   return a->frame == b->frame && a->video == b->video && a->pcm == b->pcm && a->ram == b->ram && a->pc == b->pc && a->sr == b->sr &&
          !memcmp(a->d, b->d, sizeof a->d) && !memcmp(a->a, b->a, sizeof a->a);
}

/* After frame `n` ran (`info` its evidence): keep its snapshot, and every rollback_every frames run the last ROLLBACK_DEPTH again.
 * Returns 0, or the frame that differed (its number + 1), or -1 when a snapshot failed. */
static long rollback_step(unsigned n, const RrAmigaFrameInfo *info) {
   const unsigned slot = n % (ROLLBACK_DEPTH + 1);
   unsigned m;
   int k;
   if (!rollback_bound) {
      rollback_bound = rr_amiga_snap_bound(session);
      for (k = 0; k <= ROLLBACK_DEPTH; k++) if (!(rollback_ring[k] = (uint8_t *)malloc(rollback_bound))) return -1;
   }
   if (!(rollback_size[slot] = rr_amiga_snap_save(session, rollback_ring[slot], rollback_bound))) return -1;
   rollback_info[slot] = *info;
   if (n < ROLLBACK_DEPTH || n % rollback_every) return 0;
   k = (int)((n - ROLLBACK_DEPTH) % (ROLLBACK_DEPTH + 1));
   if (!rr_amiga_snap_load(session, rollback_ring[k], rollback_size[k])) return -1;
   for (m = n - ROLLBACK_DEPTH + 1; m <= n; m++) {
      RrAmigaFrameInfo again;
      int16_t pcm[2 * 4096];
      scripted_inputs(rr_amiga_frame_count(session));
      if (rr_amiga_frame(session)) return (long)m + 1;
      rr_amiga_frame_info(session, &again);
      while (rr_amiga_audio(session, pcm, 4096)) {}
      if (!same_frame(&again, &rollback_info[m % (ROLLBACK_DEPTH + 1)])) return (long)m + 1;
      if (!(rollback_size[m % (ROLLBACK_DEPTH + 1)] = rr_amiga_snap_save(session, rollback_ring[m % (ROLLBACK_DEPTH + 1)], rollback_bound))) return -1;
   }
   return 0;
}

#define DRIVE_BLOCK 250u

static int run_headless(const char *trace_path, const char *report_path, const char *observe_path, const char *capture_path,
                        const char *resload_path, unsigned save_at, bool load_start) {
   FILE *trace = trace_path ? open_utf8(trace_path, L"wb") : NULL;
   unsigned nonblack = 0, audible = 0, n;
   bool stopped = false;
   int state_result = -1;
   /* The cylinders df0 reached in each stretch of DRIVE_BLOCK frames: a game that waits for a disk reaches none, or the first alone. */
   uint8_t *reached = rr_amiga_disk_count(session) > 1 ? (uint8_t *)calloc(frame_limit / DRIVE_BLOCK + 1, 84) : NULL;
   const char *error = "";
   if (trace_path && !trace) { fail("Cannot write the trace"); return 1; }
   if (trace) {
      int r;
      fputs("frame\tvideo\tpcm\tram\tPC\tSR", trace);
      for (r = 0; r < 8; r++) fprintf(trace, "\tD%d", r);
      for (r = 0; r < 8; r++) fprintf(trace, "\tA%d", r);
      fputc('\n', trace);
   }
   if (load_start) {
      state_result = rr_amiga_state_load(session, state_slot, RR_AMIGA_STATE_ABI, RR_AMIGA_SOURCE_IDENTITY);
      /* Exit 4: the state was refused (missing, another build or install, damaged), as the other machines' players. */
      if (state_result) { fail("The quick state could not be loaded"); if (trace) fclose(trace); return 4; }
   }
   for (n = 0; n < frame_limit; n++) {
      RrAmigaFrameInfo info;
      int16_t pcm[2 * 4096];
      scripted_inputs(rr_amiga_frame_count(session));
      if (rr_amiga_frame(session)) { stopped = true; error = rr_amiga_error(session); break; }
      if (reached) {
         const int cylinder = rr_amiga_drive_cylinder(session);
         if (cylinder >= 0 && cylinder < 84) reached[n / DRIVE_BLOCK * 84 + (unsigned)cylinder] = 1;
      }
      /* The hashes (a byte-by-byte pass over the picture and every RAM) only for the trace and the rollback check, once. */
      if (trace || rollback_every) rr_amiga_frame_info(session, &info);
      else rr_amiga_frame_seen(session, &info);
      nonblack += info.nonblack != 0;
      audible += info.audible != 0;
      if (report_path && (n + 1) % SHOWN_EVERY == 0) note_shown();
      if (trace) write_trace_line(trace, &info);
      while (rr_amiga_audio(session, pcm, 4096)) {}
      if (rollback_every) {
         static char why[96];
         const long bad = rollback_step(n, &info);
         if (bad) {
            if (bad < 0) snprintf(why, sizeof why, "rollback check: a snapshot failed at frame %u", n + 1);
            else snprintf(why, sizeof why, "rollback check: frame %ld ran differently the second time", bad);
            fail(why); stopped = true; error = why; break;
         }
      }
      if (capture_every && capture_path && (n + 1) % capture_every == 0) {
         char numbered[PATH_CAP];
         snprintf(numbered, sizeof numbered, "%s.%06u.ppm", capture_path, n + 1);
         if (!write_capture(numbered)) { fail("Cannot write the capture"); if (trace) fclose(trace); return 1; }
      }
      if (save_at && info.frame == save_at && rr_amiga_state_save(session, state_slot, RR_AMIGA_STATE_ABI, RR_AMIGA_SOURCE_IDENTITY)) {
         fail("The quick state could not be saved"); stopped = true; error = "state save failed"; break;
      }
   }
   if (trace && fclose(trace)) { fail("Cannot write the trace"); return 1; }
   if (observe_path && !rr_amiga_write_observations(session, observe_path)) { fail("Cannot write the observations"); return 1; }
   if (memory_path && !rr_amiga_write_memory(session, memory_path)) { fail("Cannot write the memory image"); return 1; }
   if (resload_path && !rr_amiga_write_resload_log(session, resload_path)) { fail("Cannot write the resload log"); return 1; }
   if (capture_path && !capture_every && !write_capture(capture_path)) { fail("Cannot write the capture"); return 1; }
   rr_amiga_finish(session);
   if (report_path) {
      FILE *r = open_utf8(report_path, L"wb");
      char escaped[400];
      size_t k = 0;
      const char *c;
      for (c = error; *c && k + 2 < sizeof escaped; c++) { if (*c == '"' || *c == '\\') escaped[k++] = '\\'; escaped[k++] = (char)((unsigned char)*c < 32 ? ' ' : *c); }
      escaped[k] = 0;
      if (!r) { fail("Cannot write the report"); return 1; }
      {
         int vx, vy, vw, vh;
         if (rr_amiga_viewport(session, &vx, &vy, &vw, &vh)) fprintf(r, "{\"view\":[%d,%d,%d,%d],", vx, vy, vw, vh);
         else fputs("{\"view\":null,", r);
      }
      {
         unsigned i;
         fputs("\"shown\":[", r);
         for (i = 0; i < shown_count; i++) fprintf(r, "%s[%d,%d]", i ? "," : "", shown[i][0], shown[i][1]);
         fputs("],", r);
      }
      {
         uint32_t ksize;
         uint16_t kcrc;
         if (rr_amiga_kickstart(session, &ksize, &kcrc))
            fprintf(r, "\"kickstart\":{\"size\":%u,\"crc16\":%u,\"interpreted\":%llu,\"native\":%llu},", ksize, kcrc,
                    (unsigned long long)rr_amiga_kickstart_interpreted_count(session),
                    (unsigned long long)rr_amiga_kickstart_native_count(session));
         else fputs("\"kickstart\":null,", r);
      }
      {
         unsigned changed;
         uint64_t digest;
         if (rr_amiga_disk(session, &changed, &digest)) fprintf(r, "\"disk\":{\"changed_tracks\":%u,\"digest\":\"%016llx\"},", changed, (unsigned long long)digest);
      }
      if (reached) {
         unsigned block, c, count;
         fprintf(r, "\"drive\":{\"block\":%u,\"cylinders\":[", DRIVE_BLOCK);
         for (block = 0; block * DRIVE_BLOCK < n; block++) {
            for (count = 0, c = 0; c < 84; c++) count += reached[block * 84 + c];
            fprintf(r, "%s%u", block ? "," : "", count);
         }
         fputs("],\"changed\":[", r);          /* the changes the session made by itself: frame, disk, fire */
         {
            uint64_t frame = 0;
            unsigned disk = 0;
            int press = 0;
            const unsigned total = rr_amiga_disk_auto_change(session, 0, &frame, &disk, &press);
            for (c = 0; c < total; c++) {
               rr_amiga_disk_auto_change(session, c, &frame, &disk, &press);
               fprintf(r, "%s[%llu,%u,%d]", c ? "," : "", (unsigned long long)frame, disk, press);
            }
         }
         fprintf(r, "],\"refused\":[%u,%u],\"loading\":%llu},", rr_amiga_disk_auto_refused(session, 0), rr_amiga_disk_auto_refused(session, 1),
                 rr_amiga_loading_frames(session));
      }
      fputs("\"blitter\":", r);
      rr_amiga_write_blitter(session, r);
      fputs(",\"agnus_denise\":", r);
      rr_amiga_write_display(session, r);
      fputc(',', r);
      fprintf(r, "\"quit\":%s,\"frames\":%u,\"stopped\":%s,\"error\":\"%s\",\"native\":%llu,\"translated\":%llu,\"swept\":%llu,\"learned\":%llu,\"walked\":%llu,\"interpreted\":%llu,\"resload_calls\":%ld,"
                 "\"nonblack_frames\":%u,\"audible_frames\":%u,\"fps\":%.4f,\"state_loaded\":%s,\"port1\":\"%s\"}\n",
              rr_amiga_quit(session) ? "true" : "false", n, stopped ? "true" : "false", escaped, (unsigned long long)rr_amiga_native_count(session),
              (unsigned long long)rr_amiga_translated_count(session), (unsigned long long)rr_amiga_swept_count(session), (unsigned long long)rr_amiga_learned_count(session), (unsigned long long)rr_amiga_walked_count(session), (unsigned long long)rr_amiga_interpreted_count(session), rr_amiga_resload_calls(session), nonblack, audible,
              RR_AMIGA_NTSC_RUN ? 59.94 : 49.92, load_start ? "true" : "false", rr_amiga_port1_device(session) ? "joystick" : "mouse");
      if (fclose(r)) { fail("Cannot write the report"); return 1; }
   }
   return stopped ? 2 : 0;
}

/* A game of several disks: the machine switched off and on keeps the disk of its drive, as the real one does (« insert the game disk and
 * reset »); told to the process that takes over, which forgets it at once. */
#define RESTART_DISK "RETRO_RECOMP_AMIGA_DISK"

static void restart_self(void) {
#ifdef _WIN32
   STARTUPINFOW si;
   PROCESS_INFORMATION pi;
   wchar_t *line = _wcsdup(GetCommandLineW());
   memset(&si, 0, sizeof si); si.cb = sizeof si;
   if (rr_amiga_disk_count(session) > 1) {
      char number[16];
      snprintf(number, sizeof number, "%u", rr_amiga_disk_index(session));
      SetEnvironmentVariableA(RESTART_DISK, number);
   }
   if (line && CreateProcessW(NULL, line, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) { CloseHandle(pi.hThread); CloseHandle(pi.hProcess); }
   free(line);
#endif
}

int main(int argc, char **argv) {
   char base_path[PATH_CAP], game_dir[PATH_CAP], saves[PATH_CAP], error[256];
   const char *install_dir = NULL, *trace_path = NULL, *report_path = NULL, *observe_path = NULL, *capture_path = NULL;
   const char *events_path = NULL, *resload_path = NULL, *slot = NULL, *save_dir_arg = NULL;
   int port1 = -1;      /* --port1: the player's choice for port 1 (RR_AMIGA_PORT1_*); -1: the window's saved one, headless follow */
   bool headless = false, reference_cpu = false, load_start = false;
   unsigned save_at = 0;
   RrAmigaGame game;
   RrAmigaFile *files = NULL;
   char *base;
   int i, result;
   memset(&game, 0, sizeof game);
   SDL_SetMainReady();
#ifdef RR_AMIGA_LINKED
   (void)rr_amiga_export_marker[0];
#endif
   for (i = 1; i < argc; i++) {
      const char *a = argv[i];
      if (!strcmp(a, "--headless")) headless = true;
      else if (!strcmp(a, "--reference-cpu")) { reference_cpu = true; interpreter_only = true; }
      else if (!strcmp(a, "--state-load-start")) load_start = true;
      else if (!strcmp(a, "--cd32-pad")) cd32_pad = true;
      else if (!strcmp(a, "--help")) {
         puts("Retro-Recomp Amiga player\n--headless --frames N --input-events FILE --trace TSV --report JSON --observations FILE --memory-image FILE\n"
              "--capture PPM --capture-every N --rollback-check N --resload-log FILE --reference-cpu --state-slot FILE --state-save-at FRAME --state-load-start\n"
              "--install DIR (a build without an embedded game: an extracted install, or a floppy game's disks and Kickstart) --saves DIR --port1 follow|mouse|joystick --cpu-factor 1|2|4 --cd32-pad");
         return 0;
      } else if (i + 1 < argc) {
         const char *v = argv[++i];
         if (!strcmp(a, "--frames")) { char *end; unsigned long n = strtoul(v, &end, 10); if (*end || !n || n > MAX_FRAMES) { fail("Invalid frame limit"); return 1; } frame_limit = (unsigned)n; }
         else if (!strcmp(a, "--input-events")) events_path = v;
         else if (!strcmp(a, "--trace")) trace_path = v;
         else if (!strcmp(a, "--report")) report_path = v;
         else if (!strcmp(a, "--observations")) observe_path = v;
         else if (!strcmp(a, "--memory-image")) memory_path = v;
         else if (!strcmp(a, "--capture")) capture_path = v;
         else if (!strcmp(a, "--rollback-check")) { char *end; unsigned long n = strtoul(v, &end, 10); if (*end || !n || n > MAX_FRAMES) { fail("Invalid rollback period"); return 1; } rollback_every = (unsigned)n; }
         else if (!strcmp(a, "--capture-every")) { char *end; unsigned long n = strtoul(v, &end, 10); if (*end || !n || n > MAX_FRAMES) { fail("Invalid capture period"); return 1; } capture_every = (unsigned)n; }
         else if (!strcmp(a, "--resload-log")) resload_path = v;
         else if (!strcmp(a, "--state-slot")) slot = v;
         else if (!strcmp(a, "--state-save-at")) { char *end; unsigned long n = strtoul(v, &end, 10); if (*end || !n || n > MAX_FRAMES) { fail("Invalid state frame"); return 1; } save_at = (unsigned)n; }
         else if (!strcmp(a, "--install")) install_dir = v;
         else if (!strcmp(a, "--saves")) save_dir_arg = v;
         else if (!strcmp(a, "--port1")) {
            if (!strcmp(v, "follow")) port1 = RR_AMIGA_PORT1_FOLLOW;
            else if (!strcmp(v, "mouse")) port1 = RR_AMIGA_PORT1_MOUSE;
            else if (!strcmp(v, "joystick")) port1 = RR_AMIGA_PORT1_JOYSTICK;
            else { fail("Invalid --port1 (follow, mouse or joystick)"); return 1; }
         }
         else if (!strcmp(a, "--cpu-factor")) {
            if (!strcmp(v, "1") || !strcmp(v, "2") || !strcmp(v, "4")) cpu_option = v[0] - '0';
            else { fail("Invalid --cpu-factor (1, 2 or 4)"); return 1; }
         }
         else { fail("Unknown option"); return 1; }
      } else { fail("Unknown option or missing value"); return 1; }
   }
   if (headless && !frame_limit) { fail("Headless mode requires a bounded --frames"); return 1; }
   if (SDL_Init(SDL_INIT_TIMER) != 0) { fprintf(stderr, "%s\n", SDL_GetError()); return 1; }
   base = SDL_GetBasePath();
   if (!base || strlen(base) >= PATH_CAP - 200) { fail("Executable directory unavailable"); return 1; }
   snprintf(base_path, sizeof base_path, "%s", base);
   SDL_free(base);
#ifdef RR_AMIGA_LINKED
   if (install_dir) { fail("An embedded game cannot load another install"); return 1; }
   if (!embedded_install(&game, &files)) { fail("The embedded install is unreadable"); return 1; }
   mouse_game = RR_AMIGA_MOUSE_GAME != 0;
   snprintf(game_dir, sizeof game_dir, "%sdatas/games/amiga-%s", base_path, RR_AMIGA_SOURCE_IDENTITY);
#else
   if (!install_dir || !load_install(install_dir, &game, &files)) { fail("This build needs --install DIR (an extracted WHDLoad install)"); return 1; }
   snprintf(game_dir, sizeof game_dir, "%sdatas/games/amiga-development", base_path);
#endif
   if (!make_dirs(game_dir)) { fail("Cannot prepare the game's data folder"); return 1; }
   snprintf(saves, sizeof saves, "%s/saves", save_dir_arg ? save_dir_arg : game_dir);
#if defined(RR_AMIGA_LINKED) && defined(RR_AMIGA_SAVES_IDENTITY)
   /* The install's saved files live in the archive's folder, shared by the games of an archive of several (the slaves of one WHDLoad
      folder see the same files); quick states and settings stay in the game's own folder. One game: the same folder as before. */
   if (!save_dir_arg) {
      char archive_dir[PATH_CAP];
      snprintf(archive_dir, sizeof archive_dir, "%sdatas/games/amiga-%s", base_path, RR_AMIGA_SAVES_IDENTITY);
      if (!make_dirs(archive_dir)) { fail("Cannot prepare the game's data folder"); return 1; }
      snprintf(saves, sizeof saves, "%s/saves", archive_dir);
   }
#endif
   if (save_dir_arg) snprintf(saves, sizeof saves, "%s", save_dir_arg);
   snprintf(state_slot, sizeof state_slot, "%s", slot ? slot : "");
   if (!slot) snprintf(state_slot, sizeof state_slot, "%s/" RR_AMIGA_STATE_FILE, game_dir);
   {  /* A multiplayer session (the converter's pipes, hostkit_session.h): every seat the same machine, saves in memory. */
      const char *pipes = getenv(RRHK_SESSION_ENV);
      game.session = !headless && pipes && *pipes;
   }
   /* This run plays on the player's own saves: a last session of the other core may no longer bring back older ones. Not in a match: a guest
      writes none, and the host's are written back at its end (the closing below). */
   const bool own_saves = !slot && !save_dir_arg && !game.session;
   if (own_saves) {
      const int aside = rr_amiga_other_session(game_dir, RR_AMIGA_OTHER_STATE_FILE);
      other_core_left = aside > 0 && !rr_amiga_has_session(game_dir, RR_AMIGA_STATE_FILE);
      if (aside) fprintf(stderr, aside > 0 ? "The other core's last session is set aside\n" : "The other core's last session could not be set aside\n");
   }
   snprintf(player_config, sizeof player_config, "%s/player.cfg", game_dir);
   snprintf(port1_config, sizeof port1_config, "%s/port1.cfg", game_dir);
   snprintf(cpu_config, sizeof cpu_config, "%s/cpu.cfg", game_dir);
   game.save_dir = saves;
   ntsc_run = game.ntsc;
   a_view_init(game.ntsc, RR_AMIGA_VIEW_X, RR_AMIGA_VIEW_Y, RR_AMIGA_VIEW_W, RR_AMIGA_VIEW_H);
   if (!headless && getenv(RESTART_DISK)) {
      const unsigned disk = (unsigned)atoi(getenv(RESTART_DISK));
      if (disk < game.disk_count) game.start_disk = disk;
#ifdef _WIN32
      SetEnvironmentVariableA(RESTART_DISK, NULL);
#endif
   }
   game.manual_disks = getenv("RETRO_RECOMP_AMIGA_MANUAL_DISKS") != NULL;      /* the drive is the player's alone */
   session = rr_amiga_open(&game, error, sizeof error);
   if (!session) { fail(error); return 1; }
   if (!headless) rr_amiga_set_alive(session, SDL_PumpEvents);
   if (!reference_cpu && !rr_amiga_set_native(session, 1)) { fail("This build has no native steps"); return 1; }
   if (observe_path) rr_amiga_set_observe(session, 1);
   if (port1 >= 0) rr_amiga_port1_mode(session, port1);
   rr_amiga_cd32_pad(session, cd32_pad ? 1 : 0);
   cpu_mhz = game.model == RR_AMIGA_MODEL_A1200 ? 14 : 7;
#if RR_AMIGA_CPU_STOCK_ONLY
   cpu_stock_only = true;
#endif
   /* Headless: the normal speed unless --cpu-factor says otherwise (the conversion never passes it); a window reads cpu.cfg. */
   if (headless && cpu_option) rr_amiga_cpu_factor(session, cpu_stock_only ? 1 : cpu_option);
   port1_option = port1;
#ifdef RR_AMIGA_LINKED
   rr_feedback_start(!headless);    /* Headless, only with RETRO_RECOMP_FEEDBACK=1. */
   /* In a window F12 can switch recording on later: the shared recorder keeps nothing while it is off. */
   if (!reference_cpu && (!headless || rr_feedback_enabled())) rr_amiga_set_recorder(session, record_note);
#endif
   if (events_path && !load_events(events_path)) { fail("Invalid input event file"); return 1; }
   if (headless) {
      result = run_headless(trace_path, report_path, observe_path, capture_path, resload_path, save_at, load_start);
   } else {
#ifdef RR_AMIGA_LINKED
      result = player_run_windowed(RR_AMIGA_GAME_TITLE " | Commodore Amiga", game.ntsc);
#else
      result = player_run_windowed("Retro-Recomp Amiga (development)", game.ntsc);
#endif
      if (own_saves || a_saves_written_back)     /* one it left while this game was open, or from before the saves of the match */
         rr_amiga_other_session(game_dir, RR_AMIGA_OTHER_STATE_FILE);
      player_store_exit();
      rr_amiga_finish(session);     /* what a floppy game wrote on its disks just before the window closed */
      rr_feedback_finish();
      if (restart_requested) restart_self();
   }
   rr_feedback_finish();     /* The exit below runs no exit handler. */
   fflush(stdout); fflush(stderr);
   /* The machine's destructor expects its emulator thread, which this host never starts: leave without it. */
   /* 4: a quick state refused at the start (its message is printed too), as the other machines' players exit; any other failure 1. */
   _Exit(result == 4 ? 4 : failed ? 1 : result);
}
