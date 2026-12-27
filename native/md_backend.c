/* RetroRecomp host adapter for the pinned segagenesisrecomp runtime.
 * The linked engine and generated code retain their upstream licences. */
#include "embedded_resources.h"
#include <string.h>
#include <stdlib.h>
#include "retro_console16.h"
#include "retro_md_game.h"
#include "game_spec.h"
#include "genesis_runtime.h"
#include "glue.h"
#include "sim_step.h"
#include "audio.h"
#include "audio/mixer.h"
#include "m68k_interp.h"
#include "m68k_decoder.h"
#include "runtime_evidence.h"
#include "crash_report.h"
#include "rb_state.h"
#include "md_ym_timers.h"
#include "md_z80_native.h"
#include "md_native_steps.h"
#include "md_battery.h"
#include "cart_save.h"
#include "md_bus_scheduler.h"
#include "md_cart.h"
#include "md_prefetch.h"
#include "console16_video.h"
#include "runtime_feedback.h"
static const uint8_t *feedback_rom;

static uint32_t pixels[RR16_WIDTH * RR16_HEIGHT];
static unsigned captured_rows, video_modes_seen, interlace_frames;
static bool audible, headless_mode;
static bool timing_enabled;
static uint64_t timing_simulation,timing_delivery;
static uint64_t timing_cpu_bus,timing_vdp;
uint64_t rr_md_engine_clock(void) {
    return timing_enabled?SDL_GetPerformanceCounter():0;
}
void rr_md_engine_phase(unsigned phase,uint64_t start) {
    if(!start)return;
    uint64_t elapsed=SDL_GetPerformanceCounter()-start;
    if(phase)timing_vdp+=elapsed;else timing_cpu_bus+=elapsed;
}
void rr_md_engine_timing(uint64_t *cpu_bus,uint64_t *vdp) {
    *cpu_bus=timing_cpu_bus;*vdp=timing_vdp;
}
void rr_md_host_timing(uint64_t *simulation,uint64_t *delivery) {
    *simulation=timing_simulation;*delivery=timing_delivery;
}
static uint64_t interpreted;
static void *cold_state;
static size_t cold_length;
static bool reset_ok = true;
static bool execution_fault;
/* A multiplayer guest never writes its cartridge save (the host's is the one that counts). */
static bool battery_writes = true;
void rr16_md_side_effects(bool allowed) { battery_writes = allowed; }
unsigned rr16_md_save_notice(void) { return rr_md_battery_notice(); }
extern void rr_md_portable_restart(uint32_t pc);
static uint64_t frame_audio_hash;
static uint64_t bytes_hash(const void *data, size_t size);
/* Probe-only PCM evidence, before host resampling/output. No playback cost. */
static uint64_t fm_samples, psg_samples, fm_nonzero, psg_nonzero;
static uint64_t fm_hash = 14695981039346656037ull, psg_hash = 14695981039346656037ull;
static unsigned fm_peak, psg_peak, frame_fm_nonzero, frame_psg_nonzero;
static uint64_t fm_active_frames, psg_active_frames;
static bool pcm_changes(const int16_t *pcm, size_t count, size_t channels) {
    for (size_t i = channels; i < count; ++i)
        if (pcm[i] != pcm[i - channels]) return true;
    return false;
}
static void audio_evidence(const int16_t *pcm, size_t count, uint64_t *samples,
                           uint64_t *nonzero, uint64_t *hash, unsigned *peak,
                           unsigned *frame_nonzero) {
    *samples += count; *frame_nonzero = 0;
    for (size_t i = 0; i < count; ++i) {
        unsigned amplitude = pcm[i] < 0 ? -(int)pcm[i] : pcm[i];
        if (amplitude) { ++*nonzero; ++*frame_nonzero; }
        if (amplitude > *peak) *peak = amplitude;
        *hash ^= (uint16_t)pcm[i]; *hash *= 1099511628211ull;
    }
}
uint64_t g_cosim_cycle;
void rr16_note_interpreted(void) { ++interpreted; }
void rr16_note_fault(void) { execution_fault = true; }
extern uint64_t glue_miss_count_any(void);
static void entry(void) { recomp_call_addr(RR_MD_ENTRY); }
static void interrupt(uint32_t pc) {
#if RR_MD_STEP_AOT
    M68kiStatus status = m68k_interp_run_handler(pc);
    if (status != M68KI_OK) {
        fprintf(stderr, "[68000 IRQ] HALT status=%d entry=%06x pc=%06x opcode=%04x\n",
                status, pc, g_m68ki_bad_pc, g_m68ki_bad_op);
        rr16_note_fault();
    }
#else
    recomp_call_addr(pc);
#endif
}
static void vblank(void) { interrupt(RR_MD_VBLANK); }
static void hblank(void) { interrupt(RR_MD_HBLANK); }
#if RR_MD_SONIC && !RR_MD_STEP_AOT
static void periodic(void) { recomp_call_addr(0x001642u); }
static void post_reset(void) { g_ram[0xf009] = 0x80; }
#endif
const GameSpec g_game_spec = {
    .display_name = RR_MD_TITLE, .short_name = RR_MD_KEY,
    .expected_rom_crc32 = RR_MD_CRC32, .expected_rom_size = RR_MD_ROM_BYTES,
    .logical_players = 2, .tier3_floor_default = RR_MD_STEP_AOT || !RR_MD_SONIC,
    .call_entry_point = entry, .call_vblank = vblank, .call_hblank = hblank,
#if RR_MD_SONIC && !RR_MD_STEP_AOT
    .call_periodic = periodic, .on_post_reset = post_reset,
    .resume_main_loop_pc = 0x003ae2u, .dispatch_main_loop_pc = 0x000388u,
#endif
};

/* Evidence is in memory only. Conversion probes explicitly request reports;
 * launching a game never creates or rotates another game's sidecar files. */
static uint8_t evidence[RT_EVIDENCE_KIND_COUNT][(RR_MD_ROM_BYTES+15u)/16u];
static int evidence_counts[RT_EVIDENCE_KIND_COUNT];
static uint64_t rom_fallback, ram_fallback;
#define RAM_VARIANT_LIMIT 2048
static M68KInstr ram_variants[RAM_VARIANT_LIMIT];
static unsigned ram_variant_count;
/* What the cap above drops is counted, never silent: every observation of a RAM instruction that no longer fits, and the distinct
 * variants among them (a table of 32-bit keys that holds up to 4,096; past that the distinct count is a lower bound and says so).
 * Those instructions stay on the counted interpreter: they are not in the report's variants, so no later pass compiles them. */
#define RAM_DROPPED_SLOTS 8192u
static uint32_t ram_dropped_keys[RAM_DROPPED_SLOTS];
static unsigned ram_dropped_distinct;
static bool ram_dropped_saturated;
static uint64_t ram_observation_overflows;
static void ram_variant_dropped(const M68KInstr *ins) {
    uint32_t key = 2166136261u;
    key = (key ^ ins->addr) * 16777619u;
    for (int n = 0; n < ins->word_count; ++n) key = (key ^ ins->words[n]) * 16777619u;
    if (!key) key = 1;
    ++ram_observation_overflows;
    for (unsigned slot = key & (RAM_DROPPED_SLOTS - 1u), tried = 0; tried < RAM_DROPPED_SLOTS; slot = (slot + 1u) & (RAM_DROPPED_SLOTS - 1u), ++tried) {
        if (ram_dropped_keys[slot] == key) return;
        if (!ram_dropped_keys[slot]) {
            if (ram_dropped_distinct >= RAM_DROPPED_SLOTS / 2u) break;
            ram_dropped_keys[slot] = key; ++ram_dropped_distinct;
            return;
        }
    }
    ram_dropped_saturated = true;
}
void rr16_note_ram_instruction(const M68KInstr *ins) {
    if (!rr_md_ram_instruction_recordable(ins)) return;
    if (rr_feedback_enabled()) {
        uint8_t bytes[16];unsigned size=ins->word_count*2;
        if(size>16)size=16;
        for(unsigned n=0;n<size/2;++n) {bytes[n*2]=(uint8_t)(ins->words[n]>>8);bytes[n*2+1]=(uint8_t)ins->words[n];}
        rr_feedback_note(RR_FB_MD_RAM,ins->addr,0,bytes,size);
    }
    for (unsigned i = 0; i < ram_variant_count; ++i) {
        const M68KInstr *other = &ram_variants[i];
        if (other->addr == ins->addr && other->word_count == ins->word_count &&
            !memcmp(other->words, ins->words, ins->word_count * sizeof(uint16_t))) return;
    }
    if (ram_variant_count < RAM_VARIANT_LIMIT) ram_variants[ram_variant_count++] = *ins;
    else ram_variant_dropped(ins);
}
void rr16_note_rom_fallback(uint32_t pc) {
    pc &= 0xffffffu;
    if (pc < 0x400000u && (RR_MD_SEGA_MAPPER || pc < RR_MD_ROM_BYTES)) {
        ++rom_fallback;
        if(rr_feedback_enabled() && rr_md_rom_fetch_offset<RR_MD_ROM_BYTES &&
           RR_MD_ROM_BYTES-rr_md_rom_fetch_offset>=8u) {
            if(feedback_rom)rr_feedback_note(RR_FB_MD_ROM,rr_md_rom_fetch_offset,pc,feedback_rom+rr_md_rom_fetch_offset,8);
        }
        runtime_evidence_add(RT_EVIDENCE_FLOOR_COVERAGE, rr_md_rom_fetch_offset, 0, "retired physical ROM instruction");
    } else if (pc >= 0xe00000u) ++ram_fallback;
}
void runtime_evidence_request_fresh(void) {}
void runtime_evidence_init(const char *s, const char *n, const uint8_t *r, size_t z) {}
int runtime_evidence_has(RuntimeEvidenceKind k, uint32_t a) {
    return k < RT_EVIDENCE_KIND_COUNT && a < RR_MD_ROM_BYTES &&
        (evidence[k][a >> 4] & (1u << ((a >> 1) & 7))) != 0;
}
int runtime_evidence_add(RuntimeEvidenceKind k, uint32_t a, uint64_t f, const char *n) {
    if (k >= RT_EVIDENCE_KIND_COUNT || a >= RR_MD_ROM_BYTES) return 0;
    /* One byte per aligned group of eight PCs. */
    unsigned index = a >> 4, mask = 1u << ((a >> 1) & 7);
    if (evidence[k][index] & mask) return 0;
    evidence[k][index] |= (uint8_t)mask; ++evidence_counts[k]; return 1;
}
void runtime_evidence_sync(RuntimeEvidenceKind k) {}
int runtime_evidence_count(RuntimeEvidenceKind k) { return k < RT_EVIDENCE_KIND_COUNT ? evidence_counts[k] : 0; }
void runtime_evidence_tick(void) {}
void runtime_evidence_flush(void) {}
uint32_t genesis_build_exe_fingerprint(void) { return 1; }
const char *genesis_build_info_string(void) { return "RetroRecomp pinned Mega Drive proof"; }
const char *exe_relative(const char *name) { return name; }

static void line_sink(void *ctx, int line, const uint32_t *row, int width) {
    if (rr16_video_copy_row(pixels, RR16_WIDTH, RR16_HEIGHT, line, row, width)) ++captured_rows;
}
extern int rr_md_exact;   /* Precision mode (md_vdp_pixels.inc, rr16_md_precision below) */
bool rr16_init(bool headless) {
    headless_mode = headless;
    const char *timing_path=getenv("RETRORECOMP_TIMING_REPORT");
    timing_enabled=!headless && timing_path && *timing_path;
    timing_simulation=timing_delivery=timing_cpu_bus=timing_vdp=0;
    rr_md_cpu_stopped = 0;
    rr_md_prefetch_reset();
    rr_md_z80_reset_evidence();
    size_t resource_size=0; const uint8_t *rom=rr_resource(103,&resource_size);
    if(!rom || resource_size!=RR_MD_ROM_BYTES)return false;
    feedback_rom=rom;
    machine_init(); rr16_md_ym_reset(); glue_init(rom, RR_MD_ROM_BYTES); audio_mixer_init();
    gbus_sram_setup(&g_machine.bus);
    rr_md_cart_attach_rom(rom,RR_MD_ROM_BYTES);
    rr_md_cart_setup(&g_machine.bus);
    /* Bit 5 is high when the optional CD unit is absent. Region and video
     * bits remain independent; standard cartridge exports do not model CD. */
    g_machine.bus.version = 0x20 | (RR_MD_OVERSEAS ? 0x80 : 0x00) | (RR_MD_PAL ? 0x40 : 0x00);
    rr16_gun_reset();
    genesis_sim_set_tick_count(0);
    crash_report_set_log_path(NULL);
    size_t size = genesis_rb_bound();
    cold_state = malloc(size);
    cold_length = cold_state ? genesis_rb_save(cold_state, size) : 0;
    /* Restore once at boot too: the engine rebuilds derived palette caches
     * on load, giving cold start and F1 the same initial presentation state. */
    if (!cold_length || !genesis_rb_load(cold_state, cold_length)) {
        free(cold_state); cold_state = NULL; glue_shutdown(); return false;
    }
    wchar_t battery_path[32768];
    if (!headless && (!rr_md_battery_path(battery_path,32768) ||
                     !rr_md_battery_open(&g_machine.bus,battery_path)) &&
        rr_md_battery_notice() != RR_CART_SAVE_NOTICE_HELD)                         /* a file held by another program: the kit's notice says it, the game starts */
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_WARNING,"RetroRecomp",
            "The cartridge save could not be loaded. The existing file is preserved. "
            "Check the file and folder permissions before playing.",NULL);
    if (headless) rr_md_battery_open(&g_machine.bus,NULL);
    /* Explicit diagnostic override for user-run Linux comparisons. Guest
     * PSG/YM generation still runs; only the host sound device is omitted. */
    const char *exact=getenv("RETRO_RECOMP_MD_EXACT");
    if (exact && !strcmp(exact,"1")) rr_md_exact = 1;   /* before the first frame: nothing is deferred yet */
    const char *no_host_audio=getenv("RETRORECOMP_HOST_TEST_NO_AUDIO");
    audible = !headless && !(no_host_audio && !strcmp(no_host_audio,"1")) && audio_init(RR_MD_PSG_HZ) == 0;
    return true;
}
void rr16_reset(void) {
    uint8_t retained[sizeof g_machine.bus.sram];
    memcpy(retained,g_machine.bus.sram,sizeof retained);
    rr16_gun_reset();
    rr_md_z80_reset_evidence();
    /* The engine snapshot includes private scheduler globals and the live
     * fiber. Reinitializing only CPU/RAM would leave old timing behind. */
#if RR_MD_STEP_AOT
    rr_md_portable_restart(0);
#endif
    reset_ok = cold_length && genesis_rb_load(cold_state, cold_length);
    rr16_md_ym_reset();
    /* Reset cancels an uncommitted chip write; committed bytes survive F1. */
    rr_md_cart_setup(&g_machine.bus);
    if (reset_ok) memcpy(g_machine.bus.sram,retained,sizeof retained);
    execution_fault = false;
    interpreted = rom_fallback = ram_fallback = 0;
    fm_samples = psg_samples = fm_nonzero = psg_nonzero = 0;
    fm_hash = psg_hash = 14695981039346656037ull;
    fm_peak = psg_peak = frame_fm_nonzero = frame_psg_nonzero = 0;
    fm_active_frames = psg_active_frames = 0;
    ram_variant_count = 0;
    ram_dropped_distinct = 0; ram_dropped_saturated = false; ram_observation_overflows = 0;
    memset(ram_dropped_keys, 0, sizeof ram_dropped_keys);
    captured_rows = video_modes_seen = interlace_frames = 0;
    memset(evidence, 0, sizeof evidence);
    memset(evidence_counts, 0, sizeof evidence_counts);
    if (audible) audio_discard_playback();
    memset(pixels, 0, sizeof(pixels));
}
/* Precision mode (HOST_KIT G10, rule 13): rr_md_exact (md_vdp_pixels.inc) puts the exact paths back, the per-pixel picture and
 * the sound CPU's immediate rendezvous. The player's wish is kept here and applied at the start of a frame where nothing is
 * deferred (md_z80_bus.inc), so a frame runs whole in one mode. RETRO_RECOMP_MD_EXACT=1 starts a run with it (the bench). */
int rr_md_exact_switchable(void);
static int precision_wish = -1;
static void precision_apply(void) {
    if (precision_wish >= 0 && rr_md_exact_switchable()) { rr_md_exact = precision_wish; precision_wish = -1; }
}
bool rr16_md_precision(int set) {
    if (set >= 0) { precision_wish = set != 0; precision_apply(); }
    return (precision_wish >= 0 ? precision_wish : rr_md_exact) != 0;
}
bool rr16_frame(uint16_t p1, uint16_t p2) {
    if (!reset_ok) return false;
    precision_apply();
    /* The VDP refreshes the active raster every frame. Clear the backing
     * margins too: H32/V28 must not retain pixels from a previous H40/V30
     * frame or differ from a freshly loaded F9 state. No visible crop. */
    memset(pixels,0,sizeof pixels);
    captured_rows = 0;
    GenesisSimInput in = {0}; in.pad[0] = p1; in.pad[1] = p2; in.human_mask = 1;
    in.pad_type[0] = in.pad_type[1] = RR_MD_SIX_BUTTONS;
    int16_t fm[8192], psg[16384]; size_t fn = 0, pn = 0;
    GenesisSimAudio audio = {fm, 4096, &fn, psg, 16384, &pn};
    GenesisSimHooks hooks = {0}; hooks.sink = line_sink;
    Uint64 simulation_started=timing_enabled?SDL_GetPerformanceCounter():0;
    int ok = genesis_sim_step(&in, &audio, &hooks);
    if(timing_enabled)timing_simulation+=SDL_GetPerformanceCounter()-simulation_started;
    unsigned mode = (g_machine.vdp.reg[12] & 1u) | ((g_machine.vdp.reg[1] & 8u) >> 2) |
                    (((g_machine.vdp.reg[12] >> 1) & 3u) << 2);
    video_modes_seen |= 1u << mode;
    interlace_frames += (g_machine.vdp.reg[12] & 6u) == 6u;
    if (headless_mode) frame_audio_hash = bytes_hash(fm,fn*2*sizeof *fm) ^
        (bytes_hash(psg,pn*sizeof *psg)*1099511628211ull);
    if (headless_mode) {
        audio_evidence(fm, fn * 2, &fm_samples, &fm_nonzero, &fm_hash, &fm_peak, &frame_fm_nonzero);
        audio_evidence(psg, pn, &psg_samples, &psg_nonzero, &psg_hash, &psg_peak, &frame_psg_nonzero);
        fm_active_frames += pcm_changes(fm, fn * 2, 2);
        psg_active_frames += pcm_changes(psg, pn, 1);
    }
    Uint64 delivery_started=timing_enabled?SDL_GetPerformanceCounter():0;
    if (audible) audio_flush(genesis_sim_tick_count(), 1, fm, fn, psg, pn);
    if(timing_enabled)timing_delivery+=SDL_GetPerformanceCounter()-delivery_started;
    if (!headless_mode && battery_writes) rr_md_battery_flush(&g_machine.bus,SDL_GetTicks64(),false);
    return ok != 0 && !execution_fault;
}
const uint32_t *rr16_pixels(void) { return pixels; }
uint64_t rr16_interpreted(void) { return interpreted; }
uint64_t rr16_audio_interpreted(void) { return rr_md_z80_fallback_opcodes(); }
const char *rr16_audio_cpu(void) {
    return rr_md_z80_fallback_opcodes() ? (rr_md_z80_native_opcodes() ? "hybrid" : "interpreted") :
           rr_md_z80_native_opcodes() ? "native" : "not_run";
}
extern int genesis_force_interp(void);
int rr_md_z80_force_reference(void) { return genesis_force_interp(); }
int rr_md_z80_probe(void) { return headless_mode && !genesis_force_interp(); }
int rr_md_z80_peek(uint16_t pc, uint8_t *value) {
    if (pc < 0x4000u) { *value = g_machine.bus.z80_ram[pc & 0x1fffu]; return 1; }
    if (pc >= 0x8000u) {
        uint32_t address = ((uint32_t)g_machine.bus.z80_bank << 15) + pc - 0x8000u;
        if ((address < 0x400000u && (RR_MD_SEGA_MAPPER || address < RR_MD_ROM_BYTES)) || (address >= 0xe00000u && address <= 0xffffffu)) {
            *value = gbus_peek8(&g_machine.bus, address); return 1;
        }
    }
    return 0; /* Opcode guards must never duplicate an I/O register read. */
}
uint64_t rr16_native_entries(void) {
    extern uint64_t g_native_insn_count;
    /* The upstream interpreter increments the total too. Report only actual
     * generated instructions, not interpreted opcodes disguised as native. */
    /* cov_mark signals a fallback as soon as it starts; it may still be
     * suspended inside a bus transaction. Subtract only retired fallback
     * instructions from the engine's retirement counter. */
    uint64_t retired = RR_MD_STEP_AOT ? rom_fallback + ram_fallback : interpreted;
    return g_native_insn_count >= retired ? g_native_insn_count - retired : 0;
}
unsigned rr16_game_mode(void) { return RR_MD_SONIC ? g_ram[0xf600] : 0; }
unsigned rr16_player_x(void) { return RR_MD_SONIC ? (g_ram[0xd008] << 8) | g_ram[0xd009] : 0; }
int rr16_visible_width(void) { return (g_machine.vdp.reg[12] & 1) ? 320 : 256; }
int rr16_visible_height(void) { return gvdp_output_height(&g_machine.vdp); }
int rr16_raster_height(void) { return gvdp_screen_height(&g_machine.vdp); }
/* The Z80's registers, one field at a time: the structure holds a `unsigned long` (32 bits on Windows, 64 on Linux), bit fields and
 * padding, so hashing its bytes gave a different value for the same Z80 on the two systems (gate G13). */
static uint64_t z80_state_hash(const z80 *z) {
    uint8_t packed[48];
    size_t n = 0;
    const uint16_t words[] = {z->pc, z->sp, z->ix, z->iy, z->mem_ptr};
    for (size_t i = 0; i < sizeof words / sizeof *words; ++i) { packed[n++] = (uint8_t)words[i]; packed[n++] = (uint8_t)(words[i] >> 8); }
    const uint8_t bytes[] = {z->a, z->b, z->c, z->d, z->e, z->h, z->l, z->a_, z->b_, z->c_, z->d_, z->e_, z->h_, z->l_, z->f_,
        z->i, z->r, (uint8_t)(z->sf | z->zf << 1 | z->yf << 2 | z->hf << 3 | z->xf << 4 | z->pf << 5 | z->nf << 6 | (unsigned)z->cf << 7),
        z->iff_delay, z->interrupt_mode, z->int_data,
        (uint8_t)(z->iff1 | z->iff2 << 1 | z->halted << 2 | z->int_pending << 3 | z->nmi_pending << 4)};
    memcpy(packed + n, bytes, sizeof bytes); n += sizeof bytes;
    for (unsigned shift = 0; shift < 32; shift += 8) packed[n++] = (uint8_t)((uint32_t)z->cyc >> shift);
    return bytes_hash(packed, n);
}
static uint64_t bytes_hash(const void *data, size_t size) {
    uint64_t hash = 14695981039346656037ull;
    const uint8_t *bytes = data;
    for (size_t i = 0; i < size; ++i) { hash ^= bytes[i]; hash *= 1099511628211ull; }
    return hash;
}
/* Multiplayer (native/hostkit/hostkit_session.h): the digest players compare, over named fields in a fixed byte order (the CPU's
 * registers one by one, never the structure with its padding), the same on Windows and Linux: 68000 registers, work RAM, VDP
 * memories and registers, Z80 registers and RAM, cartridge save. */
uint64_t rr16_md_digest(void) {
    uint8_t cpu[16 * 4 + 2 + 4 + 4];
    size_t n = 0;
    for (int i = 0; i < 8; ++i) for (unsigned s = 0; s < 32; s += 8) cpu[n++] = (uint8_t)(g_cpu.D[i] >> s);
    for (int i = 0; i < 8; ++i) for (unsigned s = 0; s < 32; s += 8) cpu[n++] = (uint8_t)(g_cpu.A[i] >> s);
    cpu[n++] = (uint8_t)g_cpu.SR; cpu[n++] = (uint8_t)(g_cpu.SR >> 8);
    for (unsigned s = 0; s < 32; s += 8) cpu[n++] = (uint8_t)(g_cpu.PC >> s);
    for (unsigned s = 0; s < 32; s += 8) cpu[n++] = (uint8_t)(g_cpu.USP >> s);
    const uint64_t parts[] = {bytes_hash(cpu, n), bytes_hash(g_ram, sizeof g_ram),
        bytes_hash(g_machine.vdp.vram, sizeof g_machine.vdp.vram), bytes_hash(g_machine.vdp.cram, sizeof g_machine.vdp.cram),
        bytes_hash(g_machine.vdp.vsram, sizeof g_machine.vdp.vsram), bytes_hash(g_machine.vdp.reg, sizeof g_machine.vdp.reg),
        z80_state_hash(&g_machine.z80), bytes_hash(g_machine.bus.z80_ram, sizeof g_machine.bus.z80_ram),
        bytes_hash(g_machine.bus.sram, gbus_sram_size(&g_machine.bus))};
    uint8_t packed[sizeof parts];
    for (size_t i = 0; i < sizeof parts / sizeof *parts; ++i)
        for (unsigned s = 0; s < 64; s += 8) packed[i * 8 + s / 8] = (uint8_t)(parts[i] >> s);
    return bytes_hash(packed, sizeof packed);
}
void rr16_report_details(FILE *file) {
    fprintf(file, ",\"retired_interpreted_opcodes\":%llu",
        RR_MD_STEP_AOT ? rom_fallback + ram_fallback : interpreted);
    fprintf(file, ",\"cpu_prefetch_hash\":\"%016llx\"",bytes_hash(&rr_md_prefetch,sizeof rr_md_prefetch));
    fprintf(file, ",\"bus_budget_misses\":%llu,\"bus_budget_pc\":%u",
            (unsigned long long)rr_md_bus_budget_misses,rr_md_bus_budget_pc);
    {
        extern uint64_t rr_md_lazy_points,rr_md_lazy_flushes,rr_md_lazy_rollbacks;
        fprintf(file, ",\"z80_deferred_points\":%llu,\"z80_deferred_flushes\":%llu,\"z80_deferred_rollbacks\":%llu",
                (unsigned long long)rr_md_lazy_points,(unsigned long long)rr_md_lazy_flushes,
                (unsigned long long)rr_md_lazy_rollbacks);
    }
    fprintf(file, ",\"active_raster_height\":%d,\"interlace_mode\":%u,\"output_row_density\":%u",
            rr16_raster_height(), (g_machine.vdp.reg[12] >> 1) & 3u,
            rr16_visible_height() / rr16_raster_height());
    fprintf(file, ",\"captured_rows\":%u,\"video_modes_seen\":%u,\"interlace_frames\":%u",
            captured_rows, video_modes_seen, interlace_frames);
    rr16_gun_report(file);
    rr_md_z80_report(file);
    fprintf(file, ",\"eeprom_kind\":%u,\"eeprom_writes\":%u,\"cartridge_state_hash\":\"%016llx\"",
        rr_md_cart_state()->eeprom.kind,rr_md_cart_state()->eeprom.completed_writes,
        bytes_hash(rr_md_cart_state(),sizeof(RrMdCartState)));
    fprintf(file, ",\"sram_bytes\":%u,\"sram_base\":%u,\"sram_end\":%u,\"sram_stride\":%u,"
            "\"sram_battery\":%u,\"sram_control\":%u,\"sram_hash\":\"%016llx\"",
            gbus_sram_size(&g_machine.bus),g_machine.bus.sram_base,g_machine.bus.sram_end,
            g_machine.bus.sram_stride,g_machine.bus.sram_battery,g_machine.bus.sram_enabled,
            bytes_hash(g_machine.bus.sram,gbus_sram_size(&g_machine.bus)));
    fprintf(file, ",\"fm_samples\":%llu,\"fm_nonzero\":%llu,\"fm_peak\":%u,\"fm_hash\":\"%016llx\","
            "\"psg_samples\":%llu,\"psg_nonzero\":%llu,\"psg_peak\":%u,\"psg_hash\":\"%016llx\","
            "\"fm_active_frames\":%llu,\"psg_active_frames\":%llu,"
            "\"z80_pc\":%u,\"z80_slice_cycles\":%llu,\"z80_ram_hash\":\"%016llx\","
            "\"z80_cpu_hash\":\"%016llx\",\"ym_timer_hash\":\"%016llx\"",
            fm_samples, fm_nonzero, fm_peak, fm_hash, psg_samples, psg_nonzero, psg_peak, psg_hash,
            fm_active_frames, psg_active_frames,
            g_machine.z80.pc, (uint64_t)g_machine.z80.cyc,
            bytes_hash(g_machine.bus.z80_ram, sizeof g_machine.bus.z80_ram),
            z80_state_hash(&g_machine.z80),
            bytes_hash(rr16_md_ym_state(), sizeof(RrMdYmTimers)));
    fprintf(file, ",\"visible_width\":%d,\"visible_height\":%d,\"raster_lines\":%u,\"frame_master_clocks\":%u,\"master_clock_hz\":%u,\"cpu_pc\":%u,\"cpu_sr\":%u,\"cpu_usp\":%u,\"cpu_ssp\":%u,\"cpu_stopped\":%u,\"console_version\":%u,\"execution_fault\":%s,"
            "\"rom_fallback_opcodes\":%llu,\"ram_fallback_opcodes\":%llu,"
            "\"cpu_hash\":\"%016llx\",\"ram_hash\":\"%016llx\",\"vram_hash\":\"%016llx\","
            "\"cram_hash\":\"%016llx\",\"vsram_hash\":\"%016llx\",\"vdp_register_hash\":\"%016llx\",\"rom_entries\":[",
            rr16_visible_width(), rr16_visible_height(), RR_MD_LINES, RR_MD_FRAME_MASTER, RR_MD_MASTER_HZ,
            g_cpu.PC & 0xffffffu, g_cpu.SR, rr_md_user_sp(), rr_md_supervisor_sp(),
            rr_md_cpu_stopped, g_machine.bus.version, execution_fault ? "true" : "false",
            rom_fallback, ram_fallback, bytes_hash(&g_cpu, sizeof g_cpu), bytes_hash(g_ram, sizeof g_ram),
            bytes_hash(g_machine.vdp.vram, sizeof g_machine.vdp.vram),
            bytes_hash(g_machine.vdp.cram, sizeof g_machine.vdp.cram),
            bytes_hash(g_machine.vdp.vsram, sizeof g_machine.vdp.vsram),
            bytes_hash(g_machine.vdp.reg, sizeof g_machine.vdp.reg));
    bool comma = false;
    for (uint32_t address = 0x200; address + 8 <= RR_MD_ROM_BYTES; address += 2) {
        if (!runtime_evidence_has(RT_EVIDENCE_FLOOR_COVERAGE, address)) continue;
        fprintf(file, "%s%u", comma ? "," : "", address); comma = true;
    }
    fprintf(file, "],\"ram_variant_limit\":%u,\"ram_observation_overflows\":%llu,\"ram_variants_dropped\":%u,\"ram_variants_dropped_exact\":%s,",
            RAM_VARIANT_LIMIT, (unsigned long long)ram_observation_overflows, ram_dropped_distinct, ram_dropped_saturated ? "false" : "true");
    fputs("\"ram_variants\":[", file);
    for (unsigned i = 0; i < ram_variant_count; ++i) {
        const M68KInstr *ins = &ram_variants[i];
        fprintf(file, "%s{\"address\":%u,\"bytes\":\"", i ? "," : "", ins->addr);
        for (int n = 0; n < ins->word_count; ++n) fprintf(file, "%04x", ins->words[n]);
        fputs("\"}", file);
    }
    fputs("]", file);
}
void rr16_trace_details(FILE *file) {
    fprintf(file, ",%06x,%04x,%08x,%04x,%d,%d,%u,%u",
            g_cpu.PC & 0xffffffu, g_cpu.SR, g_cpu.A[7], g_machine.z80.pc,
            g_machine.bus.z80_busreq, g_machine.bus.z80_reset_off,
            frame_fm_nonzero, frame_psg_nonzero);
}
uint64_t rr16_audio_fingerprint(void) {
    return fm_hash ^ (psg_hash * 1099511628211ull) ^ fm_samples ^ (psg_samples << 1);
}
uint64_t rr16_audio_frame_fingerprint(void) { return frame_audio_hash; }
size_t rr16_audio(int16_t *pcm, size_t capacity) { return 0; }
void rr16_pause(bool paused) { if (audible) audio_set_playback_enabled(!paused); }
/* Multiplayer: the size and FNV-1a 64 of the cartridge save in memory, said on stderr (a match's log shows the host's file and
 * every seat's memory agree). */
static void save_line(const char *what) {
    const GenesisBus *b=&g_machine.bus;
    if (!b->sram_present || !b->sram_battery || !b->sram_size || b->sram_size>sizeof b->sram) return;
    fprintf(stderr,"[save] %s: %u bytes, %016llx\n",what,(unsigned)b->sram_size,
            (unsigned long long)bytes_hash(b->sram,b->sram_size));
}
/* Multiplayer (hostkit.h session_save_commit): the host's save as it is in memory, written at a match's clean end. */
bool rr16_md_session_save_commit(void) {
    if (headless_mode || !rr_md_battery_commit(&g_machine.bus)) return false;
    save_line("written back to the host's file");
    return true;
}
void rr16_shutdown(void) {
    if (!battery_writes) save_line("the match's save in memory at the end");
    rr_md_z80_bus_reset();
    /* Not in a multiplayer match whose side effects are off: a guest never writes, the host only through the commit below. */
    if (!headless_mode && battery_writes && !rr_md_battery_flush(&g_machine.bus,SDL_GetTicks64(),true))
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_WARNING,"RetroRecomp",
            "The cartridge save could not be written. Check the folder permissions "
            "and available disk space.",NULL);
    if (audible) audio_close();
    free(cold_state); cold_state=NULL; cold_length=0; glue_shutdown();
}
#include "console16_state.h"
extern size_t rr_md_portable_bound(void);
extern size_t rr_md_portable_save(void *data, size_t capacity);
extern int rr_md_portable_load(const void *data, size_t size);
extern int rr_md_portable_load_cold(const void *data, size_t size);
extern void rr_md_portable_restart(uint32_t pc);
bool rr16_state_ready(void) { return !rr_md_bus_busy(); }
uint8_t *rr16_state_capture(size_t *size) {
#if RR_MD_STEP_AOT
    *size=0;
    if(!rr16_state_ready())return NULL;
    size_t core=rr_md_portable_bound(), gun=rr16_gun_state_save(NULL,0);
    *size=4+core+sizeof(RrMdYmTimers)+gun+sizeof(RrMdCartState);
    uint8_t *data=malloc(*size); if (!data) return NULL;
    uint32_t length=(uint32_t)core; memcpy(data,&length,4);
    if (rr_md_portable_save(data+4,core)!=core ||
        rr16_gun_state_save(data+4+core+sizeof(RrMdYmTimers),gun)!=gun) {
        free(data); *size=0; return NULL;
    }
    memcpy(data+4+core,rr16_md_ym_state(),sizeof(RrMdYmTimers));
    memcpy(data+4+core+sizeof(RrMdYmTimers)+gun,rr_md_cart_state(),sizeof(RrMdCartState));
    return data;
#else
    *size=0; return NULL;
#endif
}
bool rr16_state_restore(const uint8_t *data, size_t size) {
#if RR_MD_STEP_AOT
    if(!rr16_state_ready())return false;
    if (!data || size<4) return false;
    uint32_t core; memcpy(&core,data,4);
    size_t gun=rr16_gun_state_save(NULL,0);
    size_t legacy_size=(size_t)core+4+sizeof(RrMdYmTimers)+gun;
    bool legacy=size==legacy_size;
    RrMdCartState cart;
    if(!legacy) {
        if(size!=legacy_size+sizeof cart)return false;
        memcpy(&cart,data+legacy_size,sizeof cart);
        if(!rr_md_cart_valid(&cart))return false;
    } else if(!rr_md_cart_legacy_allowed())return false;
    if (!rr_md_portable_load(data+4,core)) return false;
    if (!genesis_sim_tick_count()) {
        /* F8 before the first frame resumes the boot fiber, not PC zero.
         * Restore the saved guest sections after creating it; copying the
         * process's cold snapshot here discarded saved RAM and VDP state. */
        if (!rr_md_portable_load_cold(data+4,core)) return false;
    }
    RrMdYmTimers timers; memcpy(&timers,data+4+core,sizeof timers);
    rr16_md_ym_restore(&timers);
    if (!rr16_gun_state_load(data+4+core+sizeof timers,gun)) return false;
    if(legacy)rr_md_cart_setup(&g_machine.bus);
    else if(!rr_md_cart_restore(&cart))return false;
    reset_ok=true; execution_fault=false;
    if (audible) audio_discard_playback();
    return true;
#else
    return false;
#endif
}
/* Multiplayer, a player who joins a match that runs (hostkit.h image_*): the quick state's portable form, which another
 * process of this game loads. The rollback snapshot cannot travel: it keeps this process's fiber stacks and host pointers
 * (retrorecomp/megadrive_rollback.py). A frame end inside a bus transaction has no portable form: 0, the export is refused. */
size_t rr16_md_image_bound(void) {
#if RR_MD_STEP_AOT
    return 4+rr_md_portable_bound()+sizeof(RrMdYmTimers)+rr16_gun_state_save(NULL,0)+sizeof(RrMdCartState);
#else
    return 0;
#endif
}
size_t rr16_md_image_save(void *buffer, size_t capacity) {
    size_t n=0; uint8_t *data=rr16_state_capture(&n);
    if (!data || !n || n>capacity) { free(data); return 0; }
    memcpy(buffer,data,n); free(data); return n;
}
bool rr16_md_image_load(const void *buffer, size_t size) {
    return rr16_state_restore((const uint8_t *)buffer,size);
}
