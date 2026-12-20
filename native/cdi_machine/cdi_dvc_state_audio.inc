/* Appended to the engine's mpeg1a.c (Retro-Recomp's own code, MIT): the audio decoder's stream and its synthesis filter. */
#include "cdi_dvc_state.h"

typedef struct {
    uint32_t len;
    int32_t voff[2];
    float v[2][1024];
} rr_m1a_head;

size_t rr_mpeg1a_state_size(void) { return sizeof(rr_m1a_head) + RR_DVC_AUDIO_STREAM; }

int rr_mpeg1a_state_save(const mpeg1a *a, uint8_t *out) {
    rr_m1a_head *head = (rr_m1a_head *)out;
    if (a->len > RR_DVC_AUDIO_STREAM) return 0;
    memset(out, 0, rr_mpeg1a_state_size());
    head->len = (uint32_t)a->len;
    memcpy(head->voff, a->voff, sizeof head->voff);
    memcpy(head->v, a->v, sizeof head->v);
    if (a->len) memcpy(out + sizeof *head, a->buf, a->len);
    return 1;
}

int rr_mpeg1a_state_load(mpeg1a *a, const uint8_t *in) {
    const rr_m1a_head *head = (const rr_m1a_head *)in;
    if (head->len > RR_DVC_AUDIO_STREAM) return 0;
    a->len = 0;
    if (!mpeg1a_push(a, in + sizeof *head, head->len)) return 0;
    memcpy(a->voff, head->voff, sizeof head->voff);
    memcpy(a->v, head->v, sizeof head->v);
    return 1;
}
