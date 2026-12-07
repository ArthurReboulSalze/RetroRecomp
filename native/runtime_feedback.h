#ifndef RR_RUNTIME_FEEDBACK_H
#define RR_RUNTIME_FEEDBACK_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Host-only, bounded, deduplicated observations. Neither function below does
 * filesystem I/O. The one registered exit handler merges/writes on normal exit.
 * reset and quick-state loading must not clear this session's observations. */
enum {
    RR_FB_SEGA_Z80=1, RR_FB_GB=2, RR_FB_NES_ROM=3, RR_FB_NES_RAM=4,
    RR_FB_MD_ROM=5, RR_FB_MD_RAM=6, RR_FB_MD_Z80=7,
    RR_FB_SNES_RAM=8, RR_FB_SNES_SPC=9,
    RR_FB_NG_ROM=10, RR_FB_NG_RAM=11, RR_FB_NG_Z80=12, RR_FB_X68000=13,
    RR_FB_CPS1_ROM=14, RR_FB_CPS1_RAM=15, RR_FB_CPS1_Z80=16,
    RR_FB_CPS2_ROM=17, RR_FB_CPS2_RAM=18, RR_FB_CPS2_Z80=19, RR_FB_PCE=20, RR_FB_GBA=21, RR_FB_AMIGA=22, RR_FB_PSX=23,
    RR_FB_ATARIST=24, RR_FB_N64=25, RR_FB_MSX=26, RR_FB_MSX2=27,
    /* Reserved together for 1.10.0, so that this header moves every stamp once: none of the four records yet. */
    RR_FB_ZXS=28, RR_FB_SG1000=29, RR_FB_COLECO=30, RR_FB_CPC=31,
    /* The largest kind a profile may declare (feedback_kinds); a larger one is refused as garbage. A record's kind is one byte.
     * The names above are the last this shared header takes (stamps after 1.15.0, P3): a machine added later declares its
     * numbers, 32 to 255, in its profile's feedback_kinds and names them in its own files, so that no other machine's game
     * stamp moves. tests/test_system_profiles.py checks every profile fits under it, tests/test_stamp_growth.py that no name
     * is added here. */
    RR_FB_MAX_KIND=255
};
void rr_feedback_start(int gameplay);
int rr_feedback_enabled(void);
int rr_feedback_toggle(void);
const char *rr_feedback_label(void);
int rr_feedback_pending(void);
void rr_feedback_finish(void);
void rr_feedback_note(unsigned kind, uint32_t address, uint32_t auxiliary,
                      const uint8_t *bytes, unsigned length);
#ifdef __cplusplus
}
#endif
#endif
