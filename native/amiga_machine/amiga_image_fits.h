/* What an image of an Amiga session may hold, for the parts both cores' sessions have: the inputs held and the resload state (rr_resload.h).
 * Original Retro-Recomp code, MIT. An image comes from another PC (a match) or from a file (a quick state): it is checked whole before any part
 * of it is loaded, and a refused one changes nothing. */
#pragma once
#include "amiga_session.h"
#include "rr_resload.h"
#include <cstdint>
#include <cstring>

namespace rr_amiga_image {

template <size_t N> bool ends(const char (&text)[N]) { return memchr(text, 0, N) != nullptr; }
inline bool flags_only(const uint8_t *p, size_t n) { for (size_t i = 0; i < n; i++) if (p[i] > 1) return false; return true; }

// The resload state: what the install fixed at the start is the same (`own`), the strings end, the folders being listed are in their slots, and a
// Kickstart that was loaded is the player's own (`kickstart` bytes), at the start of this install's ExpMem, which `ram(address, size)` says is there.
// The host's callbacks are never taken from an image.
template <class Ram> bool resload_fits(const RrResload &own, const RrResload &rl, size_t kickstart, Ram ram) {
    if (rl.slave_base != own.slave_base || rl.slave_version != own.slave_version || rl.slave_flags != own.slave_flags ||
        memcmp(rl.custom, own.custom, sizeof rl.custom) || rl.button_wait != own.button_wait || rl.attn_flags != own.attn_flags ||
        rl.chip_rev != own.chip_rev || rl.eclock != own.eclock || rl.monitor != own.monitor || rl.exp_mem_size != own.exp_mem_size ||
        rl.exp_mem != own.exp_mem || rl.keytrans != own.keytrans || rl.scratch != own.scratch || rl.time_days != own.time_days ||
        rl.time_mins != own.time_mins || rl.time_ticks != own.time_ticks) return false;
    if (!ends(rl.message) || !ends(rl.kick_name) || !ends(rl.kick_wanted_name)) return false;
    for (unsigned i = 0; i < RR_SCAN_SLOTS; i++)
        if (!ends(rl.scans[i].dir) || (rl.scans[i].token && (rl.scans[i].token & 15u) != i)) return false;
    if (rl.kick_loaded > 1) return false;
    return !rl.kick_loaded || ((rl.kick_size == 0x40000 || rl.kick_size == 0x80000) && kickstart == rl.kick_size &&
                               !(rl.exp_mem & (rl.kick_size - 1)) && ram(rl.exp_mem, rl.kick_size));
}

// The inputs held: the joysticks' bits (amiga_session.h), and flags.
inline bool inputs_fit(uint32_t joy, uint32_t joy2, uint32_t mouse_left, uint32_t mouse_right, uint32_t port1_joystick, const uint8_t keys[128]) {
    return !((joy | joy2) & ~0x7FFu) && mouse_left <= 1 && mouse_right <= 1 && port1_joystick <= 1 && flags_only(keys, 128);
}

}  // namespace rr_amiga_image
