/* The Digital Video cartridge's state for quick states and snapshots (Retro-Recomp's own code, MIT): a fixed size, the same bytes for the same
 * history on every system. A stream or a picture larger than the room kept for it is refused, never cut. */
#ifndef RR_CDI_DVC_STATE_H
#define RR_CDI_DVC_STATE_H

#include <stddef.h>
#include <stdint.h>

#include "dvc.h"
#include "mpeg1a.h"
#include "mpeg1v.h"

/* The largest picture kept: 416 x 320, over the cartridge's 384 x 280. */
#define RR_DVC_MAX_MB_W 26
#define RR_DVC_MAX_MB_H 20
#define RR_DVC_PICTURE (RR_DVC_MAX_MB_W * 16u * RR_DVC_MAX_MB_H * 16u)
#define RR_DVC_PICTURE_I420 (RR_DVC_PICTURE + RR_DVC_PICTURE / 2)
/* Room for the streams not yet used (their largest use seen on the players' discs is in the roadmap). */
#define RR_DVC_VIDEO_STREAM (160u * 1024u)
#define RR_DVC_AUDIO_STREAM (64u * 1024u)
#define RR_DVC_SPLIT (32u * 1024u)
#define RR_DVC_RAM (0x100000u + 0x80000u)

size_t rr_mpeg1v_state_size(void);
int rr_mpeg1v_state_save(const mpeg1v *v, uint8_t *out);
int rr_mpeg1v_state_load(mpeg1v *v, const uint8_t *in);
size_t rr_mpeg1a_state_size(void);
int rr_mpeg1a_state_save(const mpeg1a *a, uint8_t *out);
int rr_mpeg1a_state_load(mpeg1a *a, const uint8_t *in);

/* 0: nothing written (the cartridge is out, or something is larger than its room). */
size_t rr_dvc_state_size(void);
int rr_dvc_state_save(const dvc *d, uint8_t *out);
int rr_dvc_state_load(dvc *d, const uint8_t *in);
/* The match's digest of the cartridge, mixed into `hash`: registers, streams' lengths and RAM (the pictures follow from them). */
uint64_t rr_dvc_digest(const dvc *d, uint64_t hash);

#endif
