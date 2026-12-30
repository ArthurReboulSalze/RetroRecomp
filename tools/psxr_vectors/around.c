/* What the engine's interpreter (runtime/src/dirty_ram_interp.c) and its translated code name of the rest of the engine, for cpu.c: the console around the processor is not there. No header of the engine is read
 * here, so a name needs no type: a function answers 0 (« no », « nothing to do ») whatever it is given, and a variable is 0. A name that must answer something else is written out.
 * Retro-Recomp's own code (MIT). */
#include <stdint.h>
#include <stdlib.h>
uint8_t psx_read_byte(uint32_t address);
extern unsigned called;
uint8_t psx_cyc_load_byte(void *cpu, uint32_t address, uint32_t to, uint32_t reads) { (void)cpu; (void)to; (void)reads; return psx_read_byte(address); }

/* What the translated code alone asks for. */
uint64_t psx_hr_bus_callbacks[64];
volatile uint32_t g_psx_last_fn_entry;
int psx_game_text_native_ok(uint32_t address) { (void)address; return 1; }
void psx_restore_state_escape(void) {}      /* a return address read from elsewhere than the stack: the code returns just after */

/* And both. */
static uint8_t ram[1 << 21];                    /* zeros: the delay slot of a branch reads a NOP there */
uint8_t *memory_get_ram_ptr(void) { return ram; }
uint32_t g_psx_ram_size = 1u << 21, g_psx_ram_mask = (1u << 21) - 1u;
uint32_t psx_mod_memory_address(const void *cpu, uint32_t pc, uint32_t word, uint32_t address) { (void)cpu; (void)pc; (void)word; return address; }
uint32_t psx_mod_immediate_patch(uint32_t pc, uint32_t word) { (void)pc; return word; }
void psx_break(void *cpu, uint32_t code, uint32_t pc) { (void)cpu; (void)code; (void)pc; called = 9; }
int psx_break_enter_guest_vector(void *cpu, uint32_t pc) { (void)cpu; (void)pc; called = 9; return 0; }
int psx_interrupts_checked_at_current_cycle(uint32_t pc) { (void)pc; return 1; }
int dirty_ram_is_dirty(uint32_t place) { (void)place; return 1; }
int psx_ws_nclip_branch(uint32_t pc, uint32_t word, int32_t value, int taken) { (void)pc; (void)word; (void)value; return taken; }
int psx_ws_masked_reject_site(uint32_t pc, uint32_t word, uint32_t value, int taken) { (void)pc; (void)word; (void)value; return taken; }
void psx_fatal_halt(const char *why) { (void)why; exit(4); }

#define NO(name) uint64_t name(void) { return 0; }
#define ZERO(name) uint64_t name[2];
ZERO(g_debug_current_func_addr) ZERO(g_debug_last_load_pc) ZERO(g_debug_last_store_pc) ZERO(g_dirty_ram_code_gen) ZERO(g_dispatch_static_hits)
ZERO(g_exc_escape_reason) ZERO(g_psx_bail_first) ZERO(g_psx_bail_resolved) ZERO(g_psx_call_bail) ZERO(g_psx_dispatch_depth) ZERO(g_psx_func_override_hook)
ZERO(g_psx_mod_function_entry_hooks) ZERO(g_psx_mod_immediate_live) ZERO(g_psx_mod_instruction_hooks) ZERO(g_psx_ws_cull_window_n) ZERO(g_psx_ws_sxy_cull_n)
ZERO(g_rfe_escape_pending) ZERO(g_ws_backdrop_hi) ZERO(g_ws_backdrop_lo) ZERO(g_ws_bd_from_interp) ZERO(i_mask) ZERO(i_stat) ZERO(psx_cycle_count) ZERO(s_frame_count)
NO(cycles_to_next_event) NO(debug_server_poll) NO(debug_server_wait_if_paused) NO(dirty_ram_mark_executable_range) NO(fntrace_maybe_mark_game_started) NO(gte_execute)
NO(gte_precision_store_word) NO(gte_read_ctrl) NO(gte_read_data) NO(gte_write_ctrl) NO(gte_write_data) NO(overlay_fp_enabled) NO(overlay_fp_log)
NO(overlay_loader_call_native) NO(overlay_loader_dispatch) NO(overlay_loader_get_miss_reasons) NO(overlay_loader_is_candidate) NO(overlay_regs_snap)
NO(psx_bail_record) NO(psx_check_interrupts) NO(psx_check_interrupts_at) NO(psx_cyc_lwc2_read) NO(psx_deferred_switch_is_pending) NO(psx_dispatch_call)
NO(psx_exception_longjmp) NO(psx_get_freeze_diag) NO(psx_get_in_exception) NO(psx_host_read_word) NO(psx_interp_preload_close) NO(psx_interp_preload_counters)
NO(psx_interpreted_instruction_check) NO(psx_kernel_bless_dispatchable) NO(psx_kernel_patch_range_ends_at) NO(psx_mod_function_entry) NO(psx_mod_instruction)
NO(psx_mod_try_function_replacement) NO(psx_overlay_resident_crc_at) NO(psx_pgxp_alu) NO(psx_pgxp_cop2) NO(psx_pgxp_load) NO(psx_pgxp_load_delay_arm)
NO(psx_pgxp_load_delay_begin) NO(psx_pgxp_load_delay_discard) NO(psx_pgxp_load_delay_end) NO(psx_pgxp_load_delay_prepare) NO(psx_pgxp_muldiv) NO(psx_pgxp_store)
NO(psx_rfe_escape_check) NO(psx_rfe_mark_escape) NO(psx_ws_activation_margin) NO(psx_ws_angle_site) NO(psx_ws_aspect_cone_site) NO(psx_ws_auto_cull_on)
NO(psx_ws_backdrop_preload) NO(psx_ws_backdrop_ring_note) NO(psx_ws_backdrop_value) NO(psx_ws_backdrop_x) NO(psx_ws_clip_edge_width) NO(psx_ws_clip_edge_x)
NO(psx_ws_cull_bgez) NO(psx_ws_cull_bgez_hi) NO(psx_ws_cull_bltz) NO(psx_ws_cull_bltz_at) NO(psx_ws_cull_bltz_hi) NO(psx_ws_cull_keep_site) NO(psx_ws_cull_lui_hi)
NO(psx_ws_cull_packed_x_site) NO(psx_ws_cull_scale_site) NO(psx_ws_cull_slti) NO(psx_ws_cull_slti_lower) NO(psx_ws_cull_sltiu) NO(psx_ws_cull_sltu_band)
NO(psx_ws_cull_sxy_and) NO(psx_ws_cull_vxrange) NO(psx_ws_cull_window_lower) NO(psx_ws_cull_window_role) NO(psx_ws_cull_window_upper) NO(psx_ws_depth_bound)
NO(psx_ws_func_has_screen_cull) NO(psx_ws_is_backdrop_site) NO(psx_ws_is_cull_bgez_site) NO(psx_ws_is_cull_bias_lower_site) NO(psx_ws_is_cull_bias_site)
NO(psx_ws_is_cull_bltz_site) NO(psx_ws_is_cull_branch_keep_site) NO(psx_ws_is_cull_clip_edge_x_load_site) NO(psx_ws_is_cull_depth_site) NO(psx_ws_is_cull_negsub_site)
NO(psx_ws_is_cull_plane_nx_site) NO(psx_ws_is_cull_range_site) NO(psx_ws_is_cull_screen_x_site) NO(psx_ws_is_cull_slti_lower_site) NO(psx_ws_is_cull_slti_site)
NO(psx_ws_is_cull_sxy_read_site) NO(psx_ws_is_cull_vxrange_site) NO(psx_ws_is_cull_w_imm) NO(psx_ws_is_cull_xclip_load_site) NO(psx_ws_is_local_viewport_width_site)
NO(psx_ws_is_signed_x_bound_site) NO(psx_ws_local_viewport_width) NO(psx_ws_plane_nx) NO(psx_ws_player_x_bound)
NO(psx_ws_screen_x_bound) NO(psx_ws_sxy_cull_vertex_reg) NO(psx_ws_sxy_read_width) NO(psx_ws_sxy_read_x) NO(psx_ws_x_margin) NO(psx_ws_xclip_bound)
