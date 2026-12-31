/* Retro-Recomp Commodore 64 player: the windowed game (host kit) and the headless runs the conversion validates with. Original Retro-Recomp
 * code, MIT; linked with VirtualC64's core and reSID (GPL-2.0-or-later, licenses/virtualc64.md), so the program is distributed under the GPL.
 *
 * One executable for both: an exported game embeds its disks, the player's own ROMs and its start command (as resources); the reference build of
 * a conversion reads them from files. A headless run writes one trace line per frame (the evidence the conversion compares), a JSON report
 * and a capture of the last picture; its inputs come from a bounded event file keyed on the machine's frame. */
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "c64_session.h"
#include "platform_io.h"
#include "save_read.h"
#include "hostkit/hostkit_home.h"
#ifdef _WIN32
#include <windows.h>
#endif
#ifdef RR_C64_LINKED
#include "embedded_resources.h"
#include "c64_payload.h"
#endif
#ifndef RR_C64_STATE_ABI
#define RR_C64_STATE_ABI "c64-development"
#endif

#define PATH_CAP 2048
#define MAX_FRAMES 360000u
#define MAX_EVENTS 4096u

/* ---- what rrhk_computer.inc and the adapter read ---- */
static bool guest_keyboard, mouse_grab, mouse_game, input_focus = true, fast_forward, want_swap, want_eject;
static int loading_holdoff, swap_drive, swap_direction;
static const Uint8 *keys;
static int mouse_dx, mouse_dy;
static Uint32 mouse_buttons;
static unsigned width = RR_C64_PICTURE_WIDTH, height = RR_C64_PICTURE_MAX_HEIGHT;
static double aspect_ratio = 4.0 / 3.0;
static char player_config[PATH_CAP + 32], state_slot[PATH_CAP + 32], writes_path[PATH_CAP + 32], game_dir[PATH_CAP];
static RrC64Session *session;
static unsigned frame_limit, frame_number;
static bool quit_requested, failed;

static void fail(const char *message) {
   if (!failed) fprintf(stderr, "%s\n", message ? message : "failed");
   failed = true;
}

/* The kit's calls into a player's own record of what ran on the interpreter: none while nothing of this machine is native. */
void rr_feedback_start(int gameplay) { (void)gameplay; }
int rr_feedback_enabled(void) { return 0; }
int rr_feedback_toggle(void) { return 0; }
const char *rr_feedback_label(void) { return "Fallback hints unavailable"; }
int rr_feedback_pending(void) { return 0; }
void rr_feedback_finish(void) {}
#if !defined(_WIN32) && !defined(RR_C64_LINKED)
const void *rr_resource(unsigned id, size_t *size) { (void)id; *size = 0; return NULL; }
#endif

static FILE *open_utf8(const char *path, const wchar_t *mode) {
   wchar_t wide[PATH_CAP];
   return rr_from_utf8(path, wide, PATH_CAP) ? rr_fopen(wide, mode) : NULL;
}

static uint8_t *read_file(const char *path, uint32_t *size) {
   FILE *f = open_utf8(path, L"rb");
   long n;
   uint8_t *data;
   if (!f) return NULL;
   if (fseek(f, 0, SEEK_END) || (n = ftell(f)) < 0 || n > (64L << 20) || fseek(f, 0, SEEK_SET)) { fclose(f); return NULL; }
   data = (uint8_t *)malloc((size_t)n + 1);
   if (data && fread(data, 1, (size_t)n, f) != (size_t)n) { free(data); data = NULL; }
   fclose(f);
   *size = (uint32_t)n;
   return data;
}

/* Two parts written to a temporary file, then moved over the old one: a file is never half written. */
static bool write_file(const char *path, const void *head, size_t head_size, const void *data, size_t size) {
   char temporary[PATH_CAP + 48];
   wchar_t from[PATH_CAP], to[PATH_CAP];
   FILE *f;
   bool ok;
   snprintf(temporary, sizeof temporary, "%s.tmp", path);
   if (!(f = open_utf8(temporary, L"wb"))) return false;
   ok = fwrite(head, 1, head_size, f) == head_size && fwrite(data, 1, size, f) == size;
   return !fclose(f) && ok && rr_from_utf8(temporary, from, PATH_CAP) && rr_from_utf8(path, to, PATH_CAP) && rr_replace(from, to);
}

/* ---- quick states: the build's key, then the session's own state (which names its game itself). 0: done ---- */
static const char state_key[] = "RRC64-STATE-2 " RR_C64_STATE_ABI "\n";

static int state_save(const char *slot) {
   size_t bound = rr_c64_state_bound(session), size;
   uint8_t *data = (uint8_t *)malloc(bound);
   bool ok;
   if (!data) return 4;
   size = rr_c64_state_save(session, data, bound);
   ok = size && write_file(slot, state_key, sizeof state_key - 1, data, size);
   free(data);
   return ok ? 0 : 4;
}

static int state_load(const char *slot) {
   uint32_t size;
   uint8_t *data = read_file(slot, &size);
   const size_t key = sizeof state_key - 1;
   int result;
   if (!data) return 1;
   result = size > key && !memcmp(data, state_key, key) ? (rr_c64_state_load(session, data + key, size - key) ? 0 : 3) : 2;
   free(data);
   return result;
}

/* ---- a restart: the machine as the game started on it, with the disks as the game has written them ---- */
static uint8_t *power_on;
static size_t power_on_size;

/* An exported game starts where its first program does: the conversion ran the load on this same machine, at the real drive's speed, and kept the state
 * that a play from the power-on reaches at that frame (it checks that both go on alike). `--power-on` still starts with the load. */
static bool from_started(void) {
#ifdef RR_C64_LINKED
   size_t size = 0;
   const void *state = rr_resource(RR_C64_STARTED_RESOURCE, &size);
   if (state && size && rr_c64_state_load(session, state, size)) return true;
   fprintf(stderr, "The start state is not usable: the game loads from its disk.\n");
#endif
   return false;
}

/* The table of shapes the conversion taught (embedded in an exported game): it says which of the generated code's work counts as native. One that does not
 * parse is refused, and the game counts nothing as native. */
static void load_shapes(const char *path) {
   uint8_t *data = NULL;
   uint32_t size = 0;
   const void *table = NULL;
   size_t table_size = 0;
   if (path && (data = read_file(path, &size))) { table = data; table_size = size; }
#ifdef RR_C64_LINKED
   else if (!path) table = rr_resource(RR_C64_SHAPES_RESOURCE, &table_size);
#endif
   if (table && table_size && !rr_c64_shapes_load(session, table, table_size)) fprintf(stderr, "The table of shapes is not usable: nothing counts as native.\n");
   free(data);
}

static void keep_power_on(void) {
   size_t bound = rr_c64_state_bound(session);
   if ((power_on = (uint8_t *)malloc(bound))) power_on_size = rr_c64_state_save(session, power_on, bound);
}
static bool machine_restart(void) {
   uint8_t *writes = NULL;
   size_t size = rr_c64_writes_serialize(session, &writes);
   bool ok = power_on_size && rr_c64_state_load(session, power_on, power_on_size);
   if (ok && size) ok = rr_c64_writes_restore(session, writes, size) == 0;
   free(writes);
   return ok;
}

/* The machine as it first started, the disks as the export has them (what a guest plays on when the host has no writes, or too many for a match). */
static bool machine_forget_writes(void) {
   return power_on_size && rr_c64_state_load(session, power_on, power_on_size);
}

static RrSaveHold writes_hold;                   /* the file of the game's writes, when another program holds it (save_read.h) */
static void writes_tick(bool now);
#include "hostkit/adapters/rrhk_c64.inc"

/* Makes the folders of `path` (UTF-8) below its first `start` bytes, the base folder, which exists: never a drive, a share's \\server or a
 * folder above the base (on a network path those are refused, not « already there »). */
static bool make_dirs(const char *path, size_t start) {
   char part[PATH_CAP];
   wchar_t wide[PATH_CAP];
   size_t n, len = strlen(path);
   if (len >= PATH_CAP || start > len) return false;
   for (n = start ? start + 1 : 1; n <= len; n++) {
      if (n < len && path[n] != '/' && path[n] != '\\') continue;
      memcpy(part, path, n); part[n] = 0;
      if (n == 2 && part[1] == ':') continue;
      if (!rr_from_utf8(part, wide, PATH_CAP) || !rr_mkdir(wide)) return false;
   }
   return true;
}

/* ---- what the game wrote to its disks: one file per game, beside its quick state; the images never change ----
 * Written when the drive stops after a write, and at exit. A file that is not valid is kept aside as `<name>.unusable-N` and the game starts
 * from its disks: a damaged save never blocks a game. A file that another program holds is never written over (save_read.h). */
static int writes_restore(const uint8_t *data, size_t size) { return rr_c64_writes_restore(session, data, size); }
static void writes_load(void) {
   wchar_t path[PATH_CAP];
   if (writes_path[0] && rr_from_utf8(writes_path, path, PATH_CAP)) rr_save_take(&writes_hold, path, 64u << 20, writes_restore);
}

static void writes_tick(bool now) {
   uint8_t *data;
   size_t size;
   const bool due = rr_c64_writes_pending(session) != 0;
   if (writes_hold.held) { writes_hold.refused += due; return; }
   if (!writes_path[0] || !(due || now) || !(size = rr_c64_writes_serialize(session, &data))) return;
   writes_hold.failed = !write_file(writes_path, "", 0, data, size);
   if (writes_hold.failed) fprintf(stderr, "The disk writes could not be saved.\n");
   free(data);
}

/* ---- headless runs: the input events, the trace, the report ---- */
typedef struct { unsigned begin, end; char kind; int code; } Event;
static Event events[MAX_EVENTS];
static unsigned event_count;

/* "begin end kind code" per line: kind joy (control port 2, code = a bit RR_C64_JOY_*), joy1 (port 1), key (code = RR_C64_KEY), disk (code = the
 * disk's index, inserted at `begin`). Frames are the machine's own, absolute, so a resumed state sees the same inputs. */
static bool load_events(const char *path) {
   FILE *f = open_utf8(path, L"rb");
   char kind[8];
   unsigned begin, end;
   int code, fields;
   if (!f) return false;
   while ((fields = fscanf(f, "%u %u %7s %d", &begin, &end, kind, &code)) == 4) {
      Event *e = &events[event_count];
      if (event_count >= MAX_EVENTS || begin >= end || end > MAX_FRAMES) { fclose(f); return false; }
      e->begin = begin; e->end = end; e->code = code;
      if (!strcmp(kind, "joy") && code > 0 && code < 32) e->kind = 'j';
      else if (!strcmp(kind, "joy1") && code > 0 && code < 32) e->kind = 'J';
      else if (!strcmp(kind, "key") && code >= 0 && code < RR_C64_KEYS) e->kind = 'k';
      else if (!strcmp(kind, "disk") && code >= 0 && code <= RR_C64_SAVE_DISK) e->kind = 'd';
      else { fclose(f); return false; }
      event_count++;
   }
   fclose(f);
   return fields == EOF;
}

static bool scripted_inputs(uint64_t frame) {
   unsigned bits2 = 0, bits1 = 0, n;
   uint8_t held[RR_C64_KEYS];
   memset(held, 0, sizeof held);
   for (n = 0; n < event_count; n++) {
      const Event *e = &events[n];
      if (e->kind == 'd') { if (frame == e->begin && rr_c64_insert_disk(session, (unsigned)e->code)) return false; continue; }
      if (frame < e->begin || frame >= e->end) continue;
      if (e->kind == 'j') bits2 |= (unsigned)e->code;
      else if (e->kind == 'J') bits1 |= (unsigned)e->code;
      else held[e->code] = 1;
   }
   rr_c64_joystick(session, 2, bits2);
   rr_c64_joystick(session, 1, bits1);
   rr_c64_keys(session, held);
   return true;
}

static bool write_capture(const char *path) {
   const uint32_t *px = rr_c64_picture(session);
   const int lines = rr_c64_picture_height(session);
   FILE *f = open_utf8(path, L"wb");
   int n;
   if (!f) return false;
   fprintf(f, "P6\n%d %d\n255\n", RR_C64_PICTURE_WIDTH, lines);
   for (n = 0; n < lines * RR_C64_PICTURE_WIDTH; n++) {
      unsigned char rgb[3] = {(unsigned char)(px[n] >> 16), (unsigned char)(px[n] >> 8), (unsigned char)px[n]};
      fwrite(rgb, 1, 3, f);
   }
   return fclose(f) == 0;
}

typedef struct { const char *trace, *report, *capture, *shots, *keep_started, *record_shapes, *audio; unsigned save_at, reload_every, shot_every, rewind_frames; bool load_start, bare, state_bench, until_started; } Headless;

/* The machine as it stands when the first program starts, for the exported game to start from (the session's own state, which names its game). */
static bool write_started(const char *path) {
   size_t bound = rr_c64_state_bound(session), size;
   uint8_t *data = (uint8_t *)malloc(bound);
   bool ok = data && (size = rr_c64_state_save(session, data, bound)) && write_file(path, "", 0, data, size);
   free(data);
   return ok;
}

static int run_headless(const Headless *run) {
   FILE *trace = run->trace ? open_utf8(run->trace, L"wb") : NULL;
   unsigned nonblack = 0, audible = 0, n, k;
   uint8_t *kept = NULL;
   size_t kept_bound = 0;
   FILE *heard = run->audio ? open_utf8(run->audio, L"wb") : NULL;     /* --audio-out: the run's sound, raw stereo int16 at RR_C64_AUDIO_RATE */
   /* --state-bench: what a frame, a save and a load of the whole state cost (the budget of a rollback), in microseconds, over the frames after the start */
   uint64_t bench_frame = 0, bench_save = 0, bench_load = 0, bench_frames = 0, bench_states = 0, bench_bytes = 0, per_second = SDL_GetPerformanceFrequency();
   const char *error = NULL, *keep_started = run->keep_started;
   if (run->trace && !trace) { fail("Cannot write the trace"); return 1; }
   if (trace) fputs("frame\tvideo\tpcm\tram\tdrive\tPC\tA\tX\tY\tSP\tP\n", trace);
   if (run->load_start && state_load(state_slot)) { fail("The quick state could not be loaded"); if (trace) fclose(trace); return 1; }
   for (n = 0; n < frame_limit; n++) {
      RrC64FrameInfo i;
      int16_t pcm[2 * 1024];
      if (!scripted_inputs(rr_c64_frame_number(session))) { error = "a disk change was refused"; break; }
      {
         uint64_t t0 = run->state_bench ? SDL_GetPerformanceCounter() : 0;
         if (rr_c64_frame(session)) { error = rr_c64_error(session); break; }
         if (run->state_bench && !rr_c64_starting(session)) { bench_frame += SDL_GetPerformanceCounter() - t0; bench_frames++; }
      }
      {
         size_t got;
         while ((got = rr_c64_audio(session, pcm, 1024))) if (heard) fwrite(pcm, 4, got, heard);
      }
      if (run->state_bench && !rr_c64_starting(session) && n % 8 == 0) {
         size_t bound = rr_c64_state_bound(session), size;
         uint64_t t1, t2, t3;
         if (bound > kept_bound) { free(kept); kept = (uint8_t *)malloc(kept_bound = bound); }
         t1 = SDL_GetPerformanceCounter();
         size = kept ? rr_c64_state_save(session, kept, bound) : 0;
         t2 = SDL_GetPerformanceCounter();
         if (!size || !rr_c64_state_load(session, kept, size)) { error = "a state was refused"; break; }
         t3 = SDL_GetPerformanceCounter();
         bench_save += t2 - t1; bench_load += t3 - t2; bench_states++; bench_bytes = size;
      }
      if (keep_started && !rr_c64_starting(session)) {
         if (!write_started(keep_started)) { error = "the start state could not be written"; break; }
         keep_started = NULL;
      }
      if (run->until_started && !rr_c64_starting(session)) { n++; break; }                /* the load alone was asked for */
      if (run->bare) continue;                 /* what a frame costs, without the hashes of the checks */
      rr_c64_frame_info(session, &i);
      nonblack += i.nonblack != 0;
      audible += i.audible != 0;
      if (trace) fprintf(trace, "%llu\t%016llx\t%016llx\t%016llx\t%016llx\t%04x\t%02x\t%02x\t%02x\t%02x\t%02x\n", (unsigned long long)i.frame, (unsigned long long)i.video,
                         (unsigned long long)i.pcm, (unsigned long long)i.ram, (unsigned long long)i.drive, i.pc, i.a, i.x, i.y, i.sp, i.p);
      writes_tick(false);
      if (run->shot_every && i.frame % run->shot_every == 0) {
         char path[PATH_CAP + 32];
         snprintf(path, sizeof path, "%s/shot-%06llu.ppm", run->shots, (unsigned long long)i.frame);
         if (!write_capture(path)) { error = "cannot write a shot"; break; }
      }
      if (run->save_at && i.frame == run->save_at && state_save(state_slot)) { error = "the quick state could not be saved"; break; }
      if (run->reload_every && i.frame % run->reload_every == 0) {      /* the check of the states: saved and loaded back on the way, the run must not change */
         size_t bound = rr_c64_state_bound(session), size;
         if (bound > kept_bound) { free(kept); kept = (uint8_t *)malloc(kept_bound = bound); }
         if (!kept || !(size = rr_c64_state_save(session, kept, bound))) { error = "a state was refused"; break; }
         for (k = 0; k < run->rewind_frames; k++) {         /* a rollback: the machine runs on, then goes back to the state and the run goes on from there */
            int16_t lost[2 * 1024];
            if (!scripted_inputs(rr_c64_frame_number(session)) || rr_c64_frame(session)) { error = "a frame after the state was refused"; break; }
            while (rr_c64_audio(session, lost, 1024)) {}
         }
         if (error || !rr_c64_state_load(session, kept, size)) { error = error ? error : "a state was refused"; break; }
      }
   }
   free(kept);
   if (run->state_bench && bench_frames && bench_states)
      fprintf(stderr, "state bench: %llu bytes, frame %.0f us (%llu frames), save %.0f us, load %.0f us (%llu states)\n", (unsigned long long)bench_bytes,
              1e6 * (double)bench_frame / (double)per_second / (double)bench_frames, (unsigned long long)bench_frames,
              1e6 * (double)bench_save / (double)per_second / (double)bench_states, 1e6 * (double)bench_load / (double)per_second / (double)bench_states, (unsigned long long)bench_states);
   writes_tick(true);
   if (heard) fclose(heard);
   if (trace && fclose(trace)) { fail("Cannot write the trace"); return 1; }
   if (run->capture && !write_capture(run->capture)) { fail("Cannot write the capture"); return 1; }
   if (run->record_shapes) {             /* the teaching run's table of shapes (what counts as native), after the walk through the code it left in memory */
      uint8_t *table = NULL;
      size_t size = rr_c64_shapes_save(session, &table);
      bool ok = size && write_file(run->record_shapes, "", 0, table, size);
      free(table);
      if (!ok) { fail("Cannot write the table of shapes"); return 1; }
   }
   if (run->report) {
      uint64_t shapes[6], stayed[3], ops[256], drive[7];
      char top[128] = "";
      int shown, best, k;
      RrC64FrameInfo end;
      FILE *r = open_utf8(run->report, L"wb");
      rr_c64_shapes_counts(session, shapes);
      rr_c64_peddle_counts(session, stayed, ops);
      rr_c64_drive_counts(session, drive);
      rr_c64_frame_info(session, &end);
      for (shown = 0; shown < 6; shown++) {                 /* the opcodes the generated code does not write that ran, the most frequent first */
         for (best = -1, k = 0; k < 256; k++) if (ops[k] && (best < 0 || ops[k] > ops[best])) best = k;
         if (best < 0) break;
         snprintf(top + strlen(top), sizeof top - strlen(top), "%s%02X:%llu", shown ? "," : "", best, (unsigned long long)ops[best]);
         ops[best] = 0;
      }
      if (!r) { fail("Cannot write the report"); return 1; }
      fprintf(r, "{\"frames\":%u,\"stopped\":%s,\"error\":\"%s\",\"native\":%llu,\"native_observed\":%llu,\"native_swept\":%llu,\"native_reused\":%llu,\"rom_native\":%llu,\"rom_interpreted\":%llu,\"native_entries\":%llu,\"peddle_entries\":%llu,\"peddle_flagged\":%llu,\"peddle_opcodes\":\"%s\",\"fast_interpreted\":%llu,\"interpreted\":%llu,\"drive_interpreted\":%llu,\"drive_rom_native\":%llu,\"drive_rom_unlisted\":%llu,\"drive_observed\":%llu,\"drive_swept\":%llu,\"drive_reused\":%llu,\"drive_ram_unlisted\":%llu,\"drive_entries\":%llu,\"nonblack_frames\":%u,\"audible_frames\":%u,"
                 "\"fps\":%.3f,\"audio_rate\":%d,\"picture\":[%d,%d],\"disk\":%u,\"state_loaded\":%s,\"started_frame\":%llu,\"starting\":%s,\"jams\":%llu,\"drive_jams\":%llu,\"disk_writes\":%u,\"loading_frames\":%llu,\"pc\":%u,\"basic_line\":%d,\"drive_track\":%.1f,\"drive_turning\":%s}\n",
              n, error ? "true" : "false", error ? error : "", (unsigned long long)(shapes[0] + shapes[1]), (unsigned long long)shapes[0], (unsigned long long)shapes[1], (unsigned long long)shapes[2], (unsigned long long)shapes[3], (unsigned long long)shapes[4], (unsigned long long)stayed[2], (unsigned long long)stayed[0], (unsigned long long)stayed[1], top, (unsigned long long)shapes[5], (unsigned long long)rr_c64_interpreted(session), (unsigned long long)rr_c64_drive_interpreted(session),
              (unsigned long long)drive[0], (unsigned long long)drive[1], (unsigned long long)drive[2], (unsigned long long)drive[3], (unsigned long long)drive[4],
              (unsigned long long)drive[5], (unsigned long long)drive[6],
              nonblack, audible, rr_c64_refresh_rate(session), RR_C64_AUDIO_RATE, RR_C64_PICTURE_WIDTH, rr_c64_picture_height(session), rr_c64_disk_index(session),
              run->load_start ? "true" : "false", (unsigned long long)rr_c64_started_frame(session), rr_c64_starting(session) ? "true" : "false",
              (unsigned long long)rr_c64_jams(session), (unsigned long long)rr_c64_drive_jams(session), rr_c64_writes_count(session), (unsigned long long)rr_c64_loading_frames(session),
              end.pc, rr_c64_basic_line(session), rr_c64_drive_track(session), rr_c64_drive_turning(session) ? "true" : "false");
      if (fclose(r)) { fail("Cannot write the report"); return 1; }
   }
   if (error) fprintf(stderr, "frame %u: %s\n", n, error);
   return error ? 2 : 0;
}

/* ---- the game: embedded (an exported game) or read from files (the conversion's reference build) ---- */
#ifdef RR_C64_LINKED
static bool embedded(RrC64Game *game, RrC64Disk *disks) {
   RrC64Rom *const roms[4] = {&game->kernal, &game->basic, &game->characters, &game->drive};
   size_t size, n;
   for (n = 0; n < 4; n++) {
      roms[n]->data = (const uint8_t *)rr_resource(RR_C64_ROM_RESOURCE + (unsigned)n, &size);
      roms[n]->size = (uint32_t)size;
      if (!roms[n]->data || !size) return false;
   }
   for (n = 0; n < RR_C64_DISK_COUNT; n++) {
      disks[n].name = rr_c64_disks[n].name;
      disks[n].data = (const uint8_t *)rr_resource(rr_c64_disks[n].resource, &size);
      disks[n].size = (uint32_t)size;
      if (!disks[n].data || !size) return false;
   }
   game->disks = disks;
   game->disk_count = RR_C64_DISK_COUNT;
   game->start = RR_C64_START;
   game->ntsc = RR_C64_NTSC;
   return true;
}
#endif

static bool number(const char *text, unsigned limit, unsigned *out) {
   char *end;
   unsigned long k = strtoul(text, &end, 10);
   if (*end || !k || k > limit) return false;
   *out = (unsigned)k;
   return true;
}

int main(int argc, char **argv) {
   Headless run;
   const char *events_path = NULL, *slot = NULL;
#ifndef RR_C64_LINKED
   const char *rom_paths[4] = {NULL, NULL, NULL, NULL}, *disk_paths[RR_C64_MAX_DISKS];
   unsigned disk_count = 0, n;
#endif
   RrC64Disk disks[RR_C64_MAX_DISKS];
   RrC64Game game;
   bool headless = false, started = false, power_on_asked = false, native_cpu = true, native_drive = true;
   const char *shapes_path = NULL;
   char error[256];
   static char base[PATH_CAP];
   int i, result;
   memset(&game, 0, sizeof game);
   memset(&run, 0, sizeof run);
   SDL_SetMainReady();
#ifdef RR_C64_LINKED
   (void)rr_c64_export_marker[0];
#endif
   for (i = 1; i < argc; i++) {
      const char *a = argv[i];
      if (!strcmp(a, "--headless")) headless = true;
      else if (!strcmp(a, "--state-load-start")) run.load_start = true;
      else if (!strcmp(a, "--until-started")) run.until_started = true;   /* a headless run ends where the first program starts */
      else if (!strcmp(a, "--bare-frames")) run.bare = true;
      else if (!strcmp(a, "--state-bench")) run.state_bench = true;       /* the cost of a frame and of a save and a load of the state, printed at the end */
      else if (!strcmp(a, "--power-on")) power_on_asked = true;        /* play: with the load of the first program */
      else if (!strcmp(a, "--native-cpu")) native_cpu = true;          /* the 6510 on the generated code (stage 1d); --peddle-cpu: Peddle alone */
      else if (!strcmp(a, "--peddle-cpu")) native_cpu = false;
      else if (!strcmp(a, "--native-drive")) native_drive = true;      /* the same for the disk drive's own 6502 */
      else if (!strcmp(a, "--peddle-drive")) native_drive = false;
#ifdef RR_C64_LINKED
      else if (!strcmp(a, "--from-started")) started = true;           /* a headless run: without it */
#endif
#ifndef RR_C64_LINKED
      else if (!strcmp(a, "--ntsc")) game.ntsc = 1;
#endif
      else if (!strcmp(a, "--help")) {
         puts("Retro-Recomp Commodore 64 player\n--native-cpu --peddle-cpu (the 6510 on the generated code, the default, or on Peddle alone) --native-drive --peddle-drive (the same for the disk drive's 6502) --shapes FILE --record-shapes FILE\n--headless --frames N --input-events FILE --trace TSV --report JSON --capture PPM --shots DIR --shot-every N\n"
              "--power-on (play: start with the load) --from-started (headless: an exported game, without it) --started-state FILE --until-started (headless: no longer)\n"
              "--audio-out FILE --state-slot FILE --state-save-at FRAME --state-load-start --state-reload-every N --bare-frames --disk-writes FILE\n"
              "a build without an embedded game: --kernal FILE --basic FILE --characters FILE --drive FILE --disk FILE (up to 8, in order) --start COMMAND --ntsc");
         return 0;
      } else if (i + 1 < argc) {
         const char *v = argv[++i];
         bool ok = true;
         if (!strcmp(a, "--frames")) ok = number(v, MAX_FRAMES, &frame_limit);
         else if (!strcmp(a, "--input-events")) events_path = v;
         else if (!strcmp(a, "--trace")) run.trace = v;
         else if (!strcmp(a, "--report")) run.report = v;
         else if (!strcmp(a, "--capture")) run.capture = v;
         else if (!strcmp(a, "--audio-out")) run.audio = v;
         else if (!strcmp(a, "--shots")) run.shots = v;
         else if (!strcmp(a, "--started-state")) run.keep_started = v;
         else if (!strcmp(a, "--record-shapes")) run.record_shapes = v;     /* a teaching run: the table of what it ran is written at its end */
         else if (!strcmp(a, "--shapes")) shapes_path = v;                  /* a table to count by (the exported game carries its own) */
         else if (!strcmp(a, "--shot-every")) ok = number(v, MAX_FRAMES, &run.shot_every);
         else if (!strcmp(a, "--state-slot")) slot = v;
         else if (!strcmp(a, "--state-save-at")) ok = number(v, MAX_FRAMES, &run.save_at);
         else if (!strcmp(a, "--state-reload-every")) ok = number(v, MAX_FRAMES, &run.reload_every);
         else if (!strcmp(a, "--state-rewind")) ok = number(v, 64, &run.rewind_frames);       /* with --state-reload-every: run this many frames after each save, then go back to it */
         else if (!strcmp(a, "--disk-writes")) snprintf(writes_path, sizeof writes_path, "%s", v);
#ifndef RR_C64_LINKED
         else if (!strcmp(a, "--kernal")) rom_paths[0] = v;
         else if (!strcmp(a, "--basic")) rom_paths[1] = v;
         else if (!strcmp(a, "--characters")) rom_paths[2] = v;
         else if (!strcmp(a, "--drive")) rom_paths[3] = v;
         else if (!strcmp(a, "--disk")) { if (disk_count == RR_C64_MAX_DISKS) ok = false; else disk_paths[disk_count++] = v; }
         else if (!strcmp(a, "--start")) game.start = v;
#endif
         else { fail("Unknown option"); return 1; }
         if (!ok) { fprintf(stderr, "%s: invalid value\n", a); return 1; }
      } else { fail("Unknown option or missing value"); return 1; }
   }
   if (headless && !frame_limit) { fail("Headless mode requires a bounded --frames"); return 1; }
   if (run.shot_every && !run.shots) { fail("--shot-every needs --shots"); return 1; }
   if (SDL_Init(SDL_INIT_TIMER) != 0) { fprintf(stderr, "%s\n", SDL_GetError()); return 1; }
   /* The game's folder is beside the executable, or in the bundle's folder that started it (RETRO_RECOMP_HOME, hostkit/hostkit_home.h):
    * the same game keeps one set of files alone and in a bundle. Spelled as SDL_GetBasePath spells it (a separator at the end). */
   if (!rr_home_base_utf8(base, sizeof base) || strlen(base) >= PATH_CAP - 200) { fail("Executable directory unavailable"); return 1; }
#ifdef RR_C64_LINKED
   if (!embedded(&game, disks)) { fail("The embedded game is unreadable"); return 1; }
   snprintf(game_dir, sizeof game_dir, "%sdatas/games/c64-%s", base, RR_C64_SOURCE_IDENTITY);
#else
   {
      RrC64Rom *const roms[4] = {&game.kernal, &game.basic, &game.characters, &game.drive};
      for (n = 0; n < 4; n++)
         if (!rom_paths[n] || !(roms[n]->data = read_file(rom_paths[n], &roms[n]->size))) { fail("This build needs --kernal, --basic, --characters and --drive"); return 1; }
   }
   for (n = 0; n < disk_count; n++) {
      const char *name = disk_paths[n], *c;
      for (c = name; *c; c++) if (*c == '/' || *c == '\\') name = c + 1;
      disks[n].name = name;
      if (!(disks[n].data = read_file(disk_paths[n], &disks[n].size))) { fail("A --disk image is unreadable"); return 1; }
   }
   game.disks = disks;
   game.disk_count = disk_count;
   snprintf(game_dir, sizeof game_dir, "%sdatas/games/c64-development", base);
#endif
   if (!headless && !make_dirs(game_dir, strlen(base))) { fail("Cannot prepare the game's data folder"); return 1; }
   if (slot) snprintf(state_slot, sizeof state_slot, "%s", slot);
   else snprintf(state_slot, sizeof state_slot, "%s/quick.rrstate", game_dir);
   if (headless && (run.save_at || run.load_start) && !slot) { fail("States need --state-slot"); return 1; }
   snprintf(player_config, sizeof player_config, "%s/player.cfg", game_dir);
   if (!headless) snprintf(writes_path, sizeof writes_path, "%s/disk-writes.bin", game_dir);
   if (events_path && !load_events(events_path)) { fail("Invalid input event file"); return 1; }
   if (!(session = rr_c64_open(&game, error, sizeof error))) { fail(error); return 1; }
   rr_c64_set_native(session, native_cpu);
   rr_c64_set_native_drive(session, native_drive);
   if (run.record_shapes) rr_c64_shapes_teach(session, 1);
   else load_shapes(shapes_path);
   if (headless ? started : !power_on_asked) started = from_started();
   if (headless && started != rr_c64_frame_number(session) > 0) { fail("The start state was refused"); return 1; }
   if (!headless) keep_power_on();                  /* before the game's own writes come back: a restart gives them back itself */
   writes_load();
   if (headless) {
      result = run_headless(&run);
   } else {
#ifdef RR_C64_LINKED
      result = player_run_windowed(RR_C64_GAME_TITLE " | Commodore 64");
#else
      result = player_run_windowed("Retro-Recomp Commodore 64 (development)");
#endif
      writes_tick(true);
      player_store_exit();
   }
   fflush(stdout); fflush(stderr);
   _Exit(failed ? 1 : result);      /* the core's own teardown joins a thread that never ran */
}
