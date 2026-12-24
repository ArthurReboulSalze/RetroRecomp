#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <wchar.h>
#include "video/genesis_bus.h"
bool rr_md_battery_path(wchar_t *path, size_t capacity);
/* NULL path disables host persistence, including all conversion probes. */
bool rr_md_battery_open(GenesisBus *bus, const wchar_t *path);
/* What the player is to be told of the file found (cart_save.h: RR_CART_SAVE_NOTICE_HELD, or RR_CART_SAVE_NOTICE_LEFT for a damaged file, which stays where it is). */
unsigned rr_md_battery_notice(void);
bool rr_md_battery_flush(const GenesisBus *bus, uint64_t now_ms, bool force);
/* Multiplayer: the host's save written back at a match's clean end, with a one-step backup (cart_save.h). */
bool rr_md_battery_commit(const GenesisBus *bus);
