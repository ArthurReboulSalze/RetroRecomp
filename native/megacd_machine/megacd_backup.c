/* The Mega-CD's backup memory file (docs/MEGACD.md, "Saves"): the format and the machine's memory; the rules are in cart_save.c. It survives a rebuild of
 * the game: only the exact disc is checked. A file the game cannot use is never deleted, overwritten or a reason not to start: it moves to
 * "<file>.unusable-N" and the game starts formatted. Quick states are separate files. Retro-Recomp's own code, MIT. */
#include "platform_io.h"

#include "cart_save.h"
#include "megacd_backup.h"
#include <string.h>

static uint8_t saved[RR_MEGACD_BACKUP_BYTES], observed[RR_MEGACD_BACKUP_BYTES], *live;
static const RrCartSaveFormat format = {{'R', 'R', 'M', 'C', 'D', 'B', 'R', '1'}, RR_CART_SAVE_SET_ASIDE | RR_CART_SAVE_NOTICE_UNREADABLE,
                                        RR_MEGACD_BACKUP_BYTES, 0, 16};
static RrCartSave save = {&format, saved, observed};

unsigned rr_megacd_backup_notice(void) { return save.notice; }
bool rr_megacd_backup_path(wchar_t *path, size_t capacity) { return rr_cart_save_path(path, capacity); }

static const uint8_t *install(void *context, const uint8_t *payload)
{
    (void)context;
    if (payload) memcpy(live, payload, RR_MEGACD_BACKUP_BYTES);
    return live;
}
void rr_megacd_backup_open(const wchar_t *path, uint8_t *memory)
{
    live = memory;
    rr_cart_save_open(&save, path, RR_MEGACD_BACKUP_BYTES, NULL, install, NULL);
}
bool rr_megacd_backup_flush(uint64_t now_ms, bool force)
{
    if (!rr_cart_save_active(&save)) return true;
    return rr_cart_save_flush(&save, live, RR_MEGACD_BACKUP_BYTES, NULL, now_ms, force);
}
bool rr_megacd_backup_commit(void) { return rr_cart_save_active(&save) && live && rr_cart_save_commit(&save, live, RR_MEGACD_BACKUP_BYTES, NULL); }
