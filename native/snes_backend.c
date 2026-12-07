/* RetroRecomp's presentation adapter; CPU/PPU/APU remain in snesrecomp. */
#include "embedded_resources.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "retro_console16.h"
#include "runtime_feedback.h"
#include "common_cpu_infra.h"
#include "common_rtl.h"
#include "cpu_state.h"
#include "beam_frame_driver.h"
#include "snes/ppu.h"
#include "snes/interp_bridge.h"
#include "snes/snes.h"
#include "snes/joypad.h"
#include "snes/dma.h"
#include "desktop/config.h"
#include "snes_native_steps.h"
#include "snes_spc_native.h"
#include "audio_trace.h"
#include "retro_snes_game.h"
#include "console16_state.h"
#include "snes/saveload.h"
#include "snes_battery.h"
#include "snes/cx4.h"
#include "snes/snes_msu1.h"
#include "platform_io.h"
#include "retro16_state_config.h"
#include "snes/superfx.h"
#include "snes/dsp1.h"
#include "snes/sa1.h"
#include "snes/sdd1.h"
extern uint64_t rr_sdd1_dma_sessions, rr_sdd1_dma_bytes, rr_sdd1_cpu_blocks;

static uint32_t pixels[RR16_WIDTH * RR16_HEIGHT];
static uint32_t raster[RR16_WIDTH * RR16_HEIGHT];
static unsigned visible_width=256, raster_height=224, row_density=1, captured_rows;
static bool field_hires;
static bool retained_hires[2];
static uint64_t interpreted, native_entries, compiled_unobserved;
static double audio_fraction;
static bool headless_mode;
static bool overscan_seen, interlace_seen, hires_seen;
static uint64_t visible_frames;
static bool field_visible;
static uint64_t pcm_samples, pcm_nonzero, pcm_hash = 14695981039346656037ull;
static unsigned pcm_peak;
static uint64_t frame_audio_hash;
/* Liveness evidence for the activity gate, counted in frames of this process:
 * the last frame the cartridge device executed instructions and the last frame
 * with an audible (non-zero) sample. Reporting only, never part of the state. */
static uint64_t run_frames, last_device_frame, last_audible_frame, device_seen;
static struct { uint32_t pc; uint8_t bytes[4]; } ram_variants[RR_SN_RAM_VARIANT_LIMIT];
static uint16_t ram_observation_slots[RR_SN_RAM_VARIANT_LIMIT*2];
static uint64_t ram_observation_overflows;
static unsigned ram_variant_count;
/* SA-1 board: how far behind the S-CPU the coprocessor stood (master clocks) each time the S-CPU reached it. */
static uint64_t sa1_sync_samples;
static int64_t sa1_behind_max, sa1_ahead_max, sa1_synced_behind_max;
/* Samples by lateness: not late, 1-32, 33-512, 513-8192, over 8192 master clocks. */
static uint64_t sa1_behind_bucket[5];
/* Before the synchronisation: how far the SA-1 had fallen behind since the last one (the catch-up the S-CPU's access
 * forces); after it: how far it stands ahead (it runs whole instructions) and, by construction never, behind. */
void rr_snes_sa1_before(int64_t behind) {
    ++sa1_sync_samples;
    ++sa1_behind_bucket[behind <= 0 ? 0 : behind <= 32 ? 1 : behind <= 512 ? 2 : behind <= 8192 ? 3 : 4];
    if (behind > sa1_behind_max) sa1_behind_max = behind;
}
void rr_snes_sa1_after(int64_t behind) {
    if (behind > sa1_synced_behind_max) sa1_synced_behind_max = behind;
    if (-behind > sa1_ahead_max) sa1_ahead_max = -behind;
}
void debug_on_wram_write_byte(uint32_t addr, uint8_t old_val, uint8_t val) {}
void debug_on_wram_write_word(uint32_t addr, uint16_t old_val, uint16_t val) {}
void debug_on_block_enter(uint32_t pc, uint32_t a, uint32_t x, uint32_t y) {}
void Die(const char *message) {
    fprintf(stderr, "%s\n", message); exit(5);
}
struct SpcPlayer *g_spc_player;
/* Audio is consumed on this same thread, so there is no cross-thread lock. */
void RtlApuLock(void) {}
void RtlApuUnlock(void) {}
void rr16_snes_note_interpreted(uint32_t pc) { ++interpreted; }
void rr16_snes_note_native(void) { ++native_entries; }
/* RAM code run through the compiled body of its live opcode at an address no run had seen executing. It is also counted
 * by note_native (every compiled body is): the report keeps native_entries as the total, and says how many of them these are. */
void rr16_snes_note_compiled_unobserved(void) { ++compiled_unobserved; }
/* One row per address and opcode, what the generated code guards: the operands are read live, so another operand at a known place is not
 * recorded, here or in the player's hints (none is taken while their recording is off: F12 may turn it on later). */
void rr16_snes_observe_fallback(uint32_t pc) {
    uint8_t bytes[4];
    if (!headless_mode && !rr_feedback_enabled()) return;
    if (!rr_snes_read_ram_code(pc, bytes)) return;
    uint32_t slot=(((pc^bytes[0])*16777619u)^(pc>>8))*16777619u;
    slot&=RR_SN_RAM_VARIANT_LIMIT*2-1;
    while(ram_observation_slots[slot]) {
        unsigned n=ram_observation_slots[slot]-1;
        if(ram_variants[n].pc==pc && bytes[0]==ram_variants[n].bytes[0])return;
        slot=(slot+1)&(RR_SN_RAM_VARIANT_LIMIT*2-1);
    }
    rr_feedback_note(RR_FB_SNES_RAM,pc,0,bytes,4);
    if (ram_variant_count == RR_SN_RAM_VARIANT_LIMIT) {++ram_observation_overflows;return;}
    ram_observation_slots[slot]=(uint16_t)(ram_variant_count+1);
    ram_variants[ram_variant_count].pc = pc;
    memcpy(ram_variants[ram_variant_count++].bytes, bytes, 4);
}
static void save_state_extra(SaveLoadInfo *sli);
static void load_state_extra(SaveLoadInfo *sli, uint32_t version);
static void state_loaded(uint32_t version);
static const RtlGameInfo game_info = {
    .title = RR_SN_TITLE,
    .run_frame = snes_beam_frame_driver_run_frame,
    .draw_ppu_frame = snes_beam_frame_driver_draw_ppu_frame,
    .hardware_reset = snes_beam_frame_driver_reset,
    .session_reset = snes_beam_frame_driver_reset,
    .save_name_prefix = RR_SN_TITLE,
    .state_save_extra = save_state_extra,
    .state_load_extra = load_state_extra,
    .on_state_loaded = state_loaded,
};
static void start_audio_timeline(void) {
    /* The APU clock runs from power-on, even before the first CPU port write.
     * Leaving this mapping invalid makes frame-boundary sync a no-op during
     * loaders that do not touch $2140 yet, gradually starving the DSP ring. */
    Apu *apu = g_snes->apu;
    apu->portGuestAnchor = apu->portLastGuest = 0;
    apu->portTargetAnchor = apu->portLastTarget = apu->portClock;
    apu->portTimeValid = true;
    rr_snes_reset_audio_delivery();
}
/* Multiplayer (hostkit_session.h): off for a silent frame and, for a guest, for the whole session: the cartridge save is the host's. */
static bool battery_writes = true;
void rr16_snes_side_effects(bool allowed) { battery_writes = allowed; }
/* A game on the converter's list of Super Multitap games (retro_snes_game.h: RR_SN_MULTITAP, the pads it uses, 0 for the others) gets a tap
 * in console port 2 in a multiplayer session of three or four seats: seat 0 is port 1's pad, seats 1 to 4 are the tap's, the ones the
 * game does not use left unplugged. The engine's tap is not transparent (a game of two pads reads its pads another way with it), so
 * alone, and in a room of two, the game plays as before. */
#ifndef RR_SN_MULTITAP
#define RR_SN_MULTITAP 0
#endif
static bool tap_plugged;
void rr16_snes_plug_multitap(bool plug) {
    plug = plug && RR_SN_MULTITAP;
    RtlSetMultitap(1, plug);
    if (plug) for (int seat = RR_SN_MULTITAP; seat < 5; ++seat) RtlSetPadConnected(seat, 0);   /* configuring the ports plugs every seat in */
    tap_plugged = plug;
}
int rr16_snes_players(void) { return RR_SN_MULTITAP ? RR_SN_MULTITAP : 2; }
bool rr16_snes_multitap(void) { return tap_plugged; }
void rr16_snes_extra_pads(uint16_t third, uint16_t fourth) {
    if (!tap_plugged) return;
    RtlSetPadState(2, third);
    RtlSetPadState(3, fourth);
}
uint64_t rr16_snes_frame(void) { return run_frames; }
/* Precision mode (G10, rule 13; snes_video.legacy, snes_timing.apu): the pinned PPU resolver and sampler instead of the tile-row
 * and line caches, and the APU's clock-by-clock executor instead of its spans. Same pictures and samples, so nothing a snapshot,
 * a digest or a match carries depends on it. The APU runs on the game's thread here (RtlApuLock is empty). set -1 reads it. */
extern bool rr_sn_exact;
bool rr16_snes_precision(int set) {
    if (set >= 0) rr_sn_exact = set != 0;
    return rr_sn_exact;
}
bool rr16_init(bool headless) {
    headless_mode = headless;
    ram_variant_count=0;ram_observation_overflows=0;
    rr_sdd1_dma_sessions=rr_sdd1_dma_bytes=rr_sdd1_cpu_blocks=0;
    sa1_sync_samples=0;sa1_behind_max=sa1_ahead_max=sa1_synced_behind_max=0;memset(sa1_behind_bucket,0,sizeof sa1_behind_bucket);
    memset(ram_observation_slots,0,sizeof ram_observation_slots);
    const char *reference = getenv("RR_SNES_FORCE_INTERP");
    bool native = !reference || reference[0] != '1';
    rr_spc_reset_evidence();
    rr_spc_set_mode(native, headless);
    rr_snes_native_set_enabled(native);
    const char *precision = getenv("RR_SNES_PRECISION");   /* the identity bench's Precision run, headless (the player's: the F2 row) */
    if (precision && precision[0] == '1') rr_sn_exact = true;
    size_t resource_size=0; const uint8_t *rom=rr_resource(103,&resource_size);
    if(!rom || resource_size!=RR_SN_ROM_BYTES)return false;
    RtlRegisterGame(&game_info);
    if (!SnesInit(rom, RR_SN_ROM_BYTES)) return false;
    rr_snes_native_bind();
    if (g_snes->cart->ramSize != RR_SN_RAM_BYTES) return false;
    wchar_t battery_path[32768];
    if (!headless && (!rr_snes_battery_path(battery_path,32768) ||
            !rr_snes_battery_open(g_snes->cart,RR_SN_BATTERY,battery_path)))
        fputs("Cartridge save unavailable.\n",stderr);
    if (headless) rr_snes_battery_open(g_snes->cart,RR_SN_BATTERY,NULL);
    /* The player's own MSU-1 pack, beside the game: datas/msu1/<game>-<rom>/. A conversion's checks never have one. */
    if (!headless && rr_game_data_file(battery_path,32768,"msu1",RR16_STATE_NAME,RR16_STATE_ROM,""))
        rr_msu1_open(battery_path,true);
    rr16_gun_reset();
    g_interp_bridge_pc_hook = NULL;
    g_interp_bridge_bounce_hook = NULL;
    RtlEnableExtendedFrameTiming(); RtlSetAudioOutputRate(48000);
    start_audio_timeline();
    return true;
}
void rr16_reset(void) {
    rr_spc_reset_evidence();
    /* A new session starts both the architectural CPU state and its clocks.
     * RtlReset alone retains the previous CpuState, shifting APU bus timing. */
    /* MEMSEL is guest hardware state kept in an upstream host global. A cold
     * restart must not fetch boot code at the previous session's FastROM speed. */
    g_memsel = 0;
    cpu_state_init(&g_cpu, g_ram);
    RtlReset(1); start_audio_timeline(); rr16_gun_reset(); rr_msu1_reset(); audio_fraction = 0;
    pcm_samples = pcm_nonzero = pcm_peak = 0; pcm_hash = 14695981039346656037ull;
    interpreted = native_entries = compiled_unobserved = 0; ram_variant_count = 0;
    ram_observation_overflows=0;memset(ram_observation_slots,0,sizeof ram_observation_slots);
    overscan_seen = interlace_seen = hires_seen = false;
    visible_frames = 0;
    run_frames = last_device_frame = last_audible_frame = device_seen = 0;
    memset(pixels,0,sizeof pixels); memset(raster,0,sizeof raster);
    visible_width=256; raster_height=224; row_density=1; captured_rows=0;
    retained_hires[0]=retained_hires[1]=false;
}
static void observe_video_mode(const Ppu *ppu, unsigned line, void *context) {
    ++captured_rows;
    /* Boot code can briefly write every mode bit while the screen is off.
     * Observe the replayed visible lines, not that unused register state. */
    if (PPU_forcedBlank(ppu) || !PPU_brightness(ppu)) return;
    field_visible = true;
    overscan_seen |= PPU_overscan(ppu);
    interlace_seen |= PPU_interlace(ppu);
    hires_seen |= PPU_pseudoHires(ppu) || PPU_mode(ppu) == 5 || PPU_mode(ppu) == 6;
    field_hires |= PPU_pseudoHires(ppu) || PPU_mode(ppu) == 5 || PPU_mode(ppu) == 6;
}
static uint64_t chip_interpreted(void);
bool rr16_frame(uint16_t p1, uint16_t p2) {
    RtlRunFrame(p1 | ((uint32_t)p2 << 12));
    ++run_frames;
    uint64_t device = chip_interpreted();
    if (device != device_seen) { device_seen = device; last_device_frame = run_frames; }
    unsigned next_density=g_ppu->frameInterlace ? 2 : 1;
    unsigned next_height=g_ppu->frameOverscan ? 239 : 224;
    if (next_density!=row_density || next_height!=raster_height) {
        memset(raster,0,sizeof raster);retained_hires[0]=retained_hires[1]=false;
    }
    row_density=next_density; raster_height=next_height;
    PpuBeginDrawing(g_ppu, (uint8_t *)raster, RR16_WIDTH * 4, 0x80000000u);
    field_visible = field_hires = false; captured_rows=0;
    snes_beam_frame_driver_draw_ppu_frame_observed(observe_video_mode, NULL);
    retained_hires[!g_ppu->evenFrame]=field_hires;
    visible_width=(field_hires || (row_density==2 && (retained_hires[0] || retained_hires[1]))) ? 512 : 256;
    memset(pixels,0,sizeof pixels);
    for(unsigned y=0;y<raster_height*row_density;y++)
        for(unsigned x=0;x<visible_width;x++)
            pixels[y*RR16_WIDTH+x]=raster[y*RR16_WIDTH+(visible_width==512?x:x*2+1)];
    visible_frames += field_visible;
    if (!headless_mode && battery_writes) rr_snes_battery_flush(g_snes->cart,SDL_GetTicks64(),false);
    /* Probes consume the same one-frame audio block as the interactive host,
     * without opening a sound device. This exercises the live SPC/DSP clock. */
    if (headless_mode) { int16_t pcm[4096]; rr16_audio(pcm, sizeof pcm / sizeof *pcm); }
    if ((g_snes->cart->dsp1 && dsp1_hle_failed(g_snes->cart->dsp1)) ||
        (g_snes->cart->cx4 && cx4_locked(g_snes->cart->cx4))) return false;
    return !g_fail;
}
const uint32_t *rr16_pixels(void) { return pixels; }
int rr16_visible_width(void) { return visible_width; }
int rr16_visible_height(void) { return raster_height*row_density; }
int rr16_raster_height(void) { return raster_height; }
static uint64_t chip_interpreted(void) {
    return !g_snes ? 0 : cx4_instructions_executed(g_snes->cart->cx4)+
        dsp1_instructions_executed(g_snes->cart->dsp1)+
        (g_snes->cart->superfx ? g_snes->cart->superfx->instruction_count : 0)+
        (g_snes->cart->sa1 ? sa1_instructions_executed(g_snes->cart->sa1) : 0);
}
/* Main 65816 only. Cartridge-device instructions (GSU, CX4, DSP-1) are counted
 * and reported on their own line so they can neither hide nor swamp these. */
uint64_t rr16_interpreted(void) { return interpreted; }
uint64_t rr16_device_interpreted(void) { return chip_interpreted(); }
/* Every compiled body, whether its position was observed or not: the unobserved ones are `compiled_unobserved` of them. */
uint64_t rr16_native_entries(void) { return native_entries; }
uint64_t rr16_compiled_unobserved(void) { return compiled_unobserved; }
uint64_t rr16_audio_compiled_unobserved(void) { return rr_spc_compiled_unobserved_opcodes(); }
uint64_t rr16_audio_interpreted(void) { return rr_spc_interpreted_opcodes(); }
const char *rr16_audio_cpu(void) {
    return rr_spc_interpreted_opcodes() ? (rr_spc_native_opcodes() ? "hybrid" : "interpreted") :
           rr_spc_native_opcodes() ? "native" : "not_run";
}
uint64_t rr16_audio_fingerprint(void) { return pcm_hash ^ pcm_samples; }
unsigned rr16_game_mode(void) { return RR_SN_SMW ? g_ram[0x100] : 0; }
unsigned rr16_player_x(void) { return RR_SN_SMW ? g_ram[0x94] | (g_ram[0x95] << 8) : 0; }
static uint64_t bytes_hash(const void *data, size_t size) {
    uint64_t hash = 14695981039346656037ull;
    const uint8_t *bytes = data;
    for (size_t i = 0; i < size; ++i) { hash ^= bytes[i]; hash *= 1099511628211ull; }
    return hash;
}
typedef struct { SaveLoadInfo stream; uint64_t hash; } HashStream;
static void hash_state(SaveLoadInfo *stream, void *data, size_t size) {
    HashStream *out = (HashStream *)stream;
    const uint8_t *bytes = data;
    for (size_t i = 0; i < size; ++i) { out->hash ^= bytes[i]; out->hash *= 1099511628211ull; }
}
/* Multiplayer digest: the simulation state of the machine, hashed in a fixed order, the same bytes on every build.
 * It walks the engine's own *_saveload serializers (the snapshot domain), so a field the engine restores is a field the digest
 * sees. Never in it: the S-DSP output ring (its read cursor belongs to the audio thread), pointers, the host caches and the
 * diagnostic counters (dbg*). The Snes struct is not hashed as one block: each field is named below. */
typedef struct { SaveLoadInfo stream; uint64_t hash; size_t position, skip_begin, skip_end; } DigestStream;
static uint64_t digest_bytes(uint64_t hash, const void *data, size_t size) {
    const uint8_t *bytes = data;
    size_t whole = size & ~(size_t)7;
    for (size_t i = 0; i < whole; i += 8) {
        uint64_t word;
        memcpy(&word, bytes + i, 8);
        hash = (hash ^ word) * 0x9E3779B97F4A7C15ull;
        hash ^= hash >> 32;
    }
    for (size_t i = whole; i < size; ++i) { hash ^= bytes[i]; hash *= 1099511628211ull; }
    hash ^= size; hash *= 0x9E3779B97F4A7C15ull;
    return hash ^ (hash >> 29);
}
static void digest_state(SaveLoadInfo *stream, void *data, size_t size) {
    DigestStream *out = (DigestStream *)stream;
    size_t begin = out->position, end = begin + size;
    out->position = end;
    if (!data || !size) return;
    if (out->skip_end > out->skip_begin && begin < out->skip_end && end > out->skip_begin) {
        if (begin < out->skip_begin) out->hash = digest_bytes(out->hash, data, out->skip_begin - begin);
        if (end > out->skip_end) out->hash = digest_bytes(out->hash, (const uint8_t *)data + (out->skip_end - begin), end - out->skip_end);
        return;
    }
    out->hash = digest_bytes(out->hash, data, size);
}
#define DIGEST_STREAM() {{digest_state, NULL}, 14695981039346656037ull, 0, 0, 0}
/* apu_saveload writes [Apu.ram .. Apu.pad+6), the DSP region, then the SPC: the output ring is the tail of the DSP region. */
enum { DIGEST_APU_REGS = offsetof(Apu, pad) + 6 - offsetof(Apu, ram),
       DIGEST_DSP_REGION = sizeof(Dsp) - offsetof(Dsp, ram),
       DIGEST_DSP_SIM = offsetof(Dsp, sampleBuffer) - offsetof(Dsp, ram) };
/* The partitions of the last digest (cpu, wram, apu, ppu, ppu ports, dma, cartridge): a fork is named by the first that differs. */
uint64_t rr16_snes_digest_parts[7];
uint64_t rr16_snes_digest(void) {
    Snes *snes = g_snes;
    Cart *cart = snes->cart;
    uint64_t *parts = rr16_snes_digest_parts;
    /* The audio thread reads the same chips under this lock; the version names the layout the chip serializers write. */
    RtlApuLock();
    const uint32_t layout = snes_saveload_get_version();
    snes_saveload_set_version(10);
    { DigestStream s = DIGEST_STREAM();
      cpu_saveload(snes->cpu, &s.stream);
      uint32_t registers[] = {g_cpu.A, g_cpu.X, g_cpu.Y, g_cpu.S, g_cpu.D, g_cpu.DB, g_cpu.PB, g_cpu.P, g_cpu.m_flag, g_cpu.x_flag,
          g_cpu.emulation, g_cpu._flag_N, g_cpu._flag_V, g_cpu._flag_Z, g_cpu._flag_C, g_cpu._flag_I, g_cpu._flag_D, g_cpu.open_bus};
      uint64_t counters[] = {g_cpu.cycles, g_cpu.master_cycles};
      s.hash = digest_bytes(s.hash, registers, sizeof registers);
      s.hash = digest_bytes(s.hash, counters, sizeof counters);
      parts[0] = s.hash; }
    { DigestStream s = DIGEST_STREAM();
      uint64_t beam[] = {snes->hPos, snes->vPos, snes->hIrqEnabled, snes->vIrqEnabled, snes->nmiEnabled, snes->hTimer, snes->vTimer,
          snes->inNmi, snes->inIrq, snes->inVblank, snes->autoJoyRead, snes->autoJoyTimer, snes->ppuLatch, snes->multiplyA,
          snes->multiplyResult, snes->divideA, snes->divideResult, snes->rdnmiPending, snes->ramAdr, snes->joypadStrobe,
          snes->joypad1Index, snes->joypad2Index, snes->joypad1Latched, snes->joypad2Latched};
      double catchup = snes->apuCatchupCycles;
      s.hash = digest_bytes(s.hash, beam, sizeof beam);
      s.hash = digest_bytes(s.hash, &catchup, sizeof catchup);
      s.hash = digest_bytes(s.hash, snes->ram, 0x20000);
      size_t blob_size = 0;
      const void *blob = joypad_state_blob(&blob_size);
      if (blob && blob_size) s.hash = digest_bytes(s.hash, blob, blob_size);
      if (RR16_GUN) {   /* a gun cartridge: the gun's shift register and aim, so a fork there shows at the next digest */
          uint64_t gun[RR16_GUN_DIGEST_FIELDS];
          s.hash = digest_bytes(s.hash, gun, rr16_gun_digest_fields(gun, RR16_GUN_DIGEST_FIELDS) * sizeof *gun);
      }
      parts[1] = s.hash; }
    { DigestStream s = DIGEST_STREAM();
      s.skip_begin = DIGEST_APU_REGS + DIGEST_DSP_SIM; s.skip_end = DIGEST_APU_REGS + DIGEST_DSP_REGION;
      apu_saveload(snes->apu, &s.stream);
      parts[2] = s.hash; }
    { DigestStream s = DIGEST_STREAM();
      ppu_saveload(snes->ppu, &s.stream);
      parts[3] = s.hash; }
    { PpuRollbackResidue ports;
      ppu_rb_residue_get(snes->ppu, &ports);
      /* Up to the widescreen sprite classifier, which is presentation (the engine leaves it out of its own digest too). */
      parts[4] = digest_bytes(14695981039346656037ull, &ports, offsetof(PpuRollbackResidue, wsOamMotionLastLine)); }
    { DigestStream s = DIGEST_STREAM();
      dma_saveload(snes->dma, &s.stream);
      uint8_t pending = dma_hdma_pending_init_get(snes->dma);
      s.hash = digest_bytes(s.hash, &pending, 1);
      parts[5] = s.hash; }
    { DigestStream s = DIGEST_STREAM();
      cart_saveload(cart, &s.stream);
      parts[6] = s.hash; }
    snes_saveload_set_version(layout);
    RtlApuUnlock();
    return digest_bytes(14695981039346656037ull, parts, 7 * sizeof *parts);
}
void rr16_report_details(FILE *file) {
    Cart *cart=g_snes->cart;
    HashStream chip={{hash_state,NULL},14695981039346656037ull};
    if(cart->cx4) { cx4_saveload(cart->cx4,&chip.stream);cx4_saveload_clock(cart->cx4,&chip.stream); }
    if(cart->dsp1)dsp1_saveload(cart->dsp1,&chip.stream);
    if(cart->superfx)superfx_saveload(cart->superfx,&chip.stream);
    if(cart->sa1)sa1_saveload(cart->sa1,&chip.stream);
    if(cart->sdd1)sdd1_saveload(cart->sdd1,&chip.stream);
    uint64_t commands=0;
    if(cart->dsp1)for(unsigned n=0;n<256;n++)commands+=dsp1_command_count(cart->dsp1,n);
    fprintf(file,",\"cartridge_chip\":\"%s\",\"coprocessor_mode\":\"%s\","
        "\"coprocessor_state_hash\":\"%016llx\",\"coprocessor_instructions\":%llu,"
        "\"coprocessor_failed\":%u,\"main_interpreted_opcodes\":%llu,\"compiled_unobserved_opcodes\":%llu",
        cart->cx4 ? "cx4" : cart->dsp1 ? "dsp1" : cart->superfx ? "superfx" : cart->sa1 ? "sa1" : cart->sdd1 ? "sdd1" : "none",
        cart->cx4 || cart->superfx || cart->sa1 ? "interpreted" : cart->dsp1 || cart->sdd1 ? "command_model" : "not_run",chip.hash,
        chip_interpreted(),cart->cx4 ? cx4_locked(cart->cx4) : cart->dsp1 ? dsp1_hle_failed(cart->dsp1) : 0,
        interpreted,compiled_unobserved);
    if(cart->sa1)fprintf(file,",\"sa1_sync_samples\":%llu,\"sa1_behind_max\":%lld,\"sa1_synced_behind_max\":%lld,"
        "\"sa1_ahead_max\":%lld,\"sa1_behind_buckets\":[%llu,%llu,%llu,%llu,%llu]",
        (unsigned long long)sa1_sync_samples,(long long)sa1_behind_max,(long long)sa1_synced_behind_max,
        (long long)sa1_ahead_max,
        (unsigned long long)sa1_behind_bucket[0],(unsigned long long)sa1_behind_bucket[1],
        (unsigned long long)sa1_behind_bucket[2],(unsigned long long)sa1_behind_bucket[3],
        (unsigned long long)sa1_behind_bucket[4]);
    if(cart->sdd1) {
        /* The chip is a decompressor, not a processor: its "commands" are the blocks it has decompressed. */
        commands=rr_sdd1_dma_sessions+rr_sdd1_cpu_blocks;
        fprintf(file,",\"sdd1_dma_sessions\":%llu,\"sdd1_dma_bytes\":%llu,\"sdd1_cpu_blocks\":%llu",
            (unsigned long long)rr_sdd1_dma_sessions,(unsigned long long)rr_sdd1_dma_bytes,
            (unsigned long long)rr_sdd1_cpu_blocks);
    }
    fprintf(file,",\"coprocessor_commands\":%llu,\"coprocessor_failed_command\":%u",commands,
        cart->dsp1 ? dsp1_hle_failed_command(cart->dsp1) : 0);
    fprintf(file,",\"sram_bytes\":%u,\"sram_battery\":%u,\"sram_mapping\":%u,\"sram_hash\":\"%016llx\",\"save_set_aside\":%u",
        g_snes->cart->ramSize,RR_SN_BATTERY,g_snes->cart->type,
        bytes_hash(g_snes->cart->ram,g_snes->cart->ramSize),rr_snes_battery_notice());
    fprintf(file, ",\"video_standard\":\"%s\",\"field_lines\":%u,\"ppu_pal\":%u,"
        "\"overscan_seen\":%u,\"interlace_seen\":%u,\"hires_seen\":%u,"
        "\"beam_line\":%u,\"beam_column\":%u,\"irq_latches\":%u,\"irq_overshot\":%u,"
        "\"visible_frames\":%llu",
        RR_SN_PAL ? "pal" : "ntsc", RR_SN_LINES, RR_SN_PAL,
        overscan_seen, interlace_seen, hires_seen, g_snes->vPos, g_snes->hPos,
        g_snes->dbgIrqLatches, g_snes->dbgIrqOvershot, visible_frames);
    rr16_gun_report(file);
    fprintf(file,",\"visible_width\":%u,\"visible_height\":%u,\"active_raster_height\":%u,"
        "\"output_row_density\":%u,\"captured_rows\":%u,\"field_parity\":%u",
        visible_width,raster_height*row_density,raster_height,row_density,captured_rows,g_ppu->evenFrame);
    rr_spc_report(file);
    AudioTraceStats audio;
    audio_trace_get_stats(&audio);
    fprintf(file, ",\"audio_output_underflows\":%llu,\"audio_output_missing_frames\":%llu,"
        "\"audio_output_priming\":%llu,\"audio_ring_dropped\":%llu,\"audio_ring_dropped_audible\":%llu,"
        "\"audio_ring_highwater\":%u,\"audio_ring_current\":%u",
        audio.output_underflows, audio.output_missing_frames, audio.output_priming,
        audio.dropped, audio.dropped_audible, audio.occupancy_highwater, audio.occupancy_current);
    Spc *spc = g_snes->apu->spc;
    Apu *apu = g_snes->apu;
    uint16_t spc_registers[] = {spc->pc, spc->a, spc->x, spc->y, spc->sp,
        spc->c, spc->z, spc->v, spc->n, spc->i, spc->h, spc->p, spc->b,
        spc->stopped, spc->cyclesUsed};
    /* Deterministic upstream DSP snapshot excludes both host pointers. */
    HashStream dsp = {{hash_state, NULL}, 14695981039346656037ull};
    dsp_saveload(apu->dsp, &dsp.stream);
    uint64_t apu_values[] = {apu->romReadable, apu->dspAdr, apu->cpuCyclesLeft,
        apu->portClock, apu->portGuestAnchor, apu->portTargetAnchor, apu->portLastGuest,
        apu->portLastTarget, apu->portTimeValid, apu->portQTail - apu->portQHead,
        apu->timer[0].cycles, apu->timer[0].divider, apu->timer[0].target, apu->timer[0].counter, apu->timer[0].enabled,
        apu->timer[1].cycles, apu->timer[1].divider, apu->timer[1].target, apu->timer[1].counter, apu->timer[1].enabled,
        apu->timer[2].cycles, apu->timer[2].divider, apu->timer[2].target, apu->timer[2].counter, apu->timer[2].enabled};
    HashStream apu_hash = {{hash_state, NULL}, 14695981039346656037ull};
    hash_state(&apu_hash.stream, apu_values, sizeof apu_values);
    hash_state(&apu_hash.stream, apu->inPorts, sizeof apu->inPorts);
    hash_state(&apu_hash.stream, apu->outPorts, sizeof apu->outPorts);
    for (uint32_t n = apu->portQHead; n != apu->portQTail; ++n) {
        const ApuPortWrite *event = apu->portQueue + (n & (APU_PORT_QUEUE_LEN - 1));
        uint64_t fields[] = {event->target_cycle, event->port, event->val};
        hash_state(&apu_hash.stream, fields, sizeof fields);
    }
    fprintf(file, ",\"spc_pc\":%u,\"spc_cpu_hash\":\"%016llx\",\"apu_state_hash\":\"%016llx\","
        "\"dsp_state_hash\":\"%016llx\",\"pcm_samples\":%llu,\"pcm_nonzero\":%llu,"
        "\"pcm_peak\":%u,\"pcm_hash\":\"%016llx\"", spc->pc, bytes_hash(spc_registers, sizeof spc_registers),
        apu_hash.hash, dsp.hash, pcm_samples, pcm_nonzero, pcm_peak, pcm_hash);
    fprintf(file, ",\"last_device_frame\":%llu,\"last_audible_frame\":%llu",
        (unsigned long long)last_device_frame, (unsigned long long)last_audible_frame);
    /* Explicit architectural fields: never hash pointers or host padding. */
    uint16_t registers[] = {g_cpu.A, g_cpu.X, g_cpu.Y, g_cpu.S, g_cpu.D,
        g_cpu.DB, g_cpu.PB, g_cpu.P, g_cpu.m_flag, g_cpu.x_flag, g_cpu.emulation,
        g_cpu._flag_N, g_cpu._flag_V, g_cpu._flag_Z, g_cpu._flag_C,
        g_cpu._flag_I, g_cpu._flag_D, g_cpu.open_bus};
    fprintf(file, ",\"cpu_hash\":\"%016llx\",\"ram_hash\":\"%016llx\","
        "\"vram_hash\":\"%016llx\",\"cram_hash\":\"%016llx\",\"oam_hash\":\"%016llx\","
        "\"high_oam_hash\":\"%016llx\",\"apu_ram_hash\":\"%016llx\","
        "\"cpu_cycles\":%llu,\"master_cycles\":%llu,\"cpu_pc\":%u,\"apu_cycles\":%u",
        bytes_hash(registers, sizeof registers), bytes_hash(g_ram, sizeof g_ram),
        bytes_hash(g_ppu->vram, sizeof g_ppu->vram), bytes_hash(g_ppu->cgram, sizeof g_ppu->cgram),
        bytes_hash(g_ppu->oam, sizeof g_ppu->oam), bytes_hash(g_ppu->highOam, sizeof g_ppu->highOam),
        bytes_hash(g_snes->apu->ram, sizeof g_snes->apu->ram),
        (unsigned long long)g_cpu.cycles, (unsigned long long)g_cpu.master_cycles,
        interp_bridge_lle_resume_pc(), g_snes->apu->cycles);
    fprintf(file,",\"ram_observation_overflows\":%llu,\"ram_variants\":[",ram_observation_overflows);
    for (unsigned n = 0; n < ram_variant_count; ++n) {
        fprintf(file, "%s{\"address\":%u,\"bytes\":\"%02x%02x%02x%02x\"}", n ? "," : "",
            ram_variants[n].pc, ram_variants[n].bytes[0], ram_variants[n].bytes[1],
            ram_variants[n].bytes[2], ram_variants[n].bytes[3]);
    }
    fputs("]", file);
}
size_t rr16_audio(int16_t *pcm, size_t capacity) {
    /* Consume exactly one guest frame, carrying fractional host samples. */
    audio_fraction += 48000.0 * RR16_FRAME_SECONDS * RtlLastFramePeriods();
    size_t frames = (size_t)audio_fraction;
    if (frames > capacity / 2) frames = capacity / 2;
    audio_fraction -= frames;
    RtlRenderAudio(pcm, (int)frames, 2);
    if (headless_mode) {
        frame_audio_hash = 14695981039346656037ull;
        pcm_samples += frames * 2;
        for (size_t i = 0; i < frames * 2; ++i) {
            unsigned amplitude = pcm[i] < 0 ? -(int)pcm[i] : pcm[i];
            pcm_nonzero += amplitude != 0;
            if (amplitude) last_audible_frame = run_frames;
            if (amplitude > pcm_peak) pcm_peak = amplitude;
            pcm_hash ^= (uint16_t)pcm[i]; pcm_hash *= 1099511628211ull;
            frame_audio_hash ^= (uint16_t)pcm[i]; frame_audio_hash *= 1099511628211ull;
        }
    }
    return frames * 2;
}
void rr16_pause(bool paused) {}
uint64_t rr16_audio_frame_fingerprint(void) { return frame_audio_hash; }
unsigned rr16_save_notice(void) { return rr_snes_battery_notice(); }
bool rr16_cartridge_save(const wchar_t *path) {
    return g_snes && rr_snes_battery_open(g_snes->cart,RR_SN_BATTERY,path);
}
void rr16_shutdown(void) {
    if (!g_snes) return;
    if (battery_writes && !rr_snes_battery_flush(g_snes->cart,SDL_GetTicks64(),true))
        fputs("Cartridge save could not be written.\n",stderr);
    rr_snes_native_set_enabled(false);
    rr_msu1_close();
    snes_free(g_snes);g_snes=NULL;
}
extern void rr_snes_save_delivery(SaveLoadInfo *sli);
extern void rr_snes_load_delivery(SaveLoadInfo *sli);
extern void rr_snes_apply_delivery(void);
extern void rr_snes_driver_save(uint32_t state[2]);
extern bool rr_snes_driver_load(const uint32_t state[2]);
extern void rr_sn_raster_rebase(void);
static bool loaded_execution_ok;
static uint8_t loaded_gun[256], loaded_msu1[RR_MSU1_STATE_BYTES];
static uint32_t loaded_driver[2];
static double loaded_fraction;
static uint32_t loaded_video[8];
/* Architectural PPU ports/latches, excluding every renderer/host pointer.
 * The pinned saveload window carries registers and memories only. */
enum { RR_SN_PPU_PORT_BYTES=offsetof(Ppu,extraLeftCur)-offsetof(Ppu,vramPointer) };
static uint8_t loaded_ppu_ports[RR_SN_PPU_PORT_BYTES];
static void save_state_extra(SaveLoadInfo *sli) {
    uint32_t magic=0x31535252; sli->func(sli,&magic,4);
    RtlSaveExecutionState(sli); rr_snes_save_delivery(sli);
    if(g_snes->cart->cx4)cx4_saveload_clock(g_snes->cart->cx4,sli);
    uint32_t driver[2]; rr_snes_driver_save(driver); sli->func(sli,driver,sizeof driver);
    sli->func(sli,&audio_fraction,sizeof audio_fraction);
    uint32_t video[8]={visible_width,raster_height,row_density,g_ppu->evenFrame,g_ppu->frameOverscan,g_ppu->frameInterlace,
                       retained_hires[0],retained_hires[1]};
    sli->func(sli,video,sizeof video);
    sli->func(sli,&g_ppu->vramPointer,RR_SN_PPU_PORT_BYTES);
    /* The retained picture is presentation: a rollback snapshot leaves it out (the replayed frames draw it again). */
    uint8_t picture=!RtlIsRollbackSave(); sli->func(sli,&picture,1);
    if(picture) sli->func(sli,raster,sizeof raster);
    uint8_t gun[256]; size_t n=rr16_gun_state_save(NULL,0);
    if (n<=sizeof gun) { rr16_gun_state_save(gun,n); sli->func(sli,gun,n); }
    uint8_t msu1[RR_MSU1_STATE_BYTES]; rr_msu1_state_save(msu1); sli->func(sli,msu1,sizeof msu1);
}
static void load_state_extra(SaveLoadInfo *sli, uint32_t version) {
    uint32_t magic=0; sli->func(sli,&magic,4);
    loaded_execution_ok=magic==0x31535252 && RtlLoadExecutionState(sli);
    if (!loaded_execution_ok) return;
    rr_snes_load_delivery(sli);
    if(g_snes->cart->cx4)cx4_saveload_clock(g_snes->cart->cx4,sli);
    sli->func(sli,loaded_driver,sizeof loaded_driver);
    sli->func(sli,&loaded_fraction,sizeof loaded_fraction);
    uint32_t *video=loaded_video; sli->func(sli,video,sizeof loaded_video);
    if((video[0]!=256 && video[0]!=512) || (video[1]!=224 && video[1]!=239) ||
            (video[2]!=1 && video[2]!=2) || video[3]>1 || video[4]>1 || video[5]>1 || video[6]>1 || video[7]>1) {
        loaded_execution_ok=false; return;
    }
    visible_width=video[0];raster_height=video[1];row_density=video[2];
    sli->func(sli,loaded_ppu_ports,sizeof loaded_ppu_ports);
    uint8_t picture=2; sli->func(sli,&picture,1);
    if(picture>1) { loaded_execution_ok=false; return; }
    if(picture) sli->func(sli,raster,sizeof raster);
    size_t n=rr16_gun_state_save(NULL,0);
    if (n>sizeof loaded_gun) { loaded_execution_ok=false; return; }
    sli->func(sli,loaded_gun,n);
    sli->func(sli,loaded_msu1,sizeof loaded_msu1);
    if(!rr_msu1_state_valid(loaded_msu1)) loaded_execution_ok=false;
}
static void state_loaded(uint32_t version) {
    if (!loaded_execution_ok) return;
    RtlApuLock(); RtlApplyExecutionState(); rr_snes_apply_delivery(); RtlApuUnlock();
    memcpy(&g_ppu->vramPointer,loaded_ppu_ports,sizeof loaded_ppu_ports);
    g_ppu->evenFrame=loaded_video[3];g_ppu->frameOverscan=loaded_video[4];g_ppu->frameInterlace=loaded_video[5];
    retained_hires[0]=loaded_video[6];retained_hires[1]=loaded_video[7];
    rr_sn_raster_rebase();          /* the field being recorded starts from the loaded PPU, not the timeline the load left */
    loaded_execution_ok=rr_snes_driver_load(loaded_driver) &&
        rr16_gun_state_load(loaded_gun,rr16_gun_state_save(NULL,0));
    rr_msu1_state_load(loaded_msu1);
    audio_fraction=loaded_fraction;
}
bool rr16_state_ready(void) { return true; }
uint8_t *rr16_state_capture(size_t *size) {
    *size=RtlSaveSnapshotToMemory(NULL,0);
    uint8_t *data=*size ? malloc(*size) : NULL;
    if (data && RtlSaveSnapshotToMemory(data,*size)!=*size) { free(data); data=NULL; *size=0; }
    return data;
}
bool rr16_state_restore(const uint8_t *data, size_t size) {
    loaded_execution_ok=false;
    return RtlLoadSnapshotFromMemory(data,size) && loaded_execution_ok;
}
/* The cartridge save of a session (hostkit.h session_save): the battery RAM of the board (the save RAM, the SA-1's BW-RAM, the Super FX's
 * game pak RAM), exactly what the game reads back at power-on; 0 for a board without a battery. */
size_t rr16_snes_session_save(void *out, size_t capacity) {
    if (!g_snes || !RR_SN_BATTERY || !g_snes->cart->ram || !g_snes->cart->ramSize) return 0;
    const size_t size = g_snes->cart->ramSize;
    if (!out) return size;
    if (capacity < size) return 0;
    memcpy(out, g_snes->cart->ram, size);
    return size;
}
/* The host's save written back once at a clean end of the match (hostkit.h session_save_commit): the battery RAM as it is now in memory
 * to the host's own file, atomically, the file it replaces kept as "<file>.bak". The periodic and exit flushes stay off in a match. */
bool rr16_snes_battery_board(void) { return RR_SN_BATTERY != 0; }
bool rr16_snes_session_save_commit(void) {
    if (!g_snes || !RR_SN_BATTERY) return false;
    return rr_snes_battery_commit(g_snes->cart);
}
bool rr16_snes_session_save_put(const void *in, size_t size) {
    if (!g_snes || !in || !RR_SN_BATTERY || size != g_snes->cart->ramSize || !g_snes->cart->ram) return false;
    memcpy(g_snes->cart->ram, in, size);
    return true;
}
/* Multiplayer snapshot (hostkit.h): the engine's rollback snapshot (guest state of every chip, the execution residue) in a buffer the
 * kit owns, the S-DSP output ring blanked so equal states write equal bytes. The bound is measured once, by one save. */
size_t rr16_snes_snap_bound(void) {
    static size_t bound;
    if (!g_snes) return 0;
    if (!bound) {
        const size_t capacity = RtlRollbackSnapshotBound();
        uint8_t *scratch = malloc(capacity);
        const size_t used = scratch ? RtlNetplaySnapshotToMemory(scratch, capacity) : 0;
        free(scratch);
        bound = used ? used + 16384 : 0;
    }
    return bound;
}
size_t rr16_snes_snap_save(void *buffer, size_t capacity) {
    return g_snes && buffer ? RtlNetplaySnapshotToMemory(buffer, capacity) : 0;
}
bool rr16_snes_snap_load(const void *buffer, size_t size) {
    if (!g_snes || !buffer || size > rr16_snes_snap_bound()) return false;
    loaded_execution_ok = false;
    return RtlRollbackLoadFromMemory(buffer, size) && loaded_execution_ok;
}
