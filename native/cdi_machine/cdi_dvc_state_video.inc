/* Appended to the engine's mpeg1v.c (Retro-Recomp's own code, MIT): what the video decoder keeps between two calls. The fields of the picture
 * being decoded live only inside one call of mpeg1v_next. */
#include "cdi_dvc_state.h"

typedef struct {
    int32_t seq, width, height, mbw, mbh, older, newer, shown;
    uint32_t time_code, len;
    double rate;
    uint8_t intra_q[64], inter_q[64];
    int32_t type[3], temporal[3];
    uint32_t tc[3];
} rr_m1v_head;

size_t rr_mpeg1v_state_size(void) { return sizeof(rr_m1v_head) + 3 * RR_DVC_PICTURE_I420 + RR_DVC_VIDEO_STREAM; }

int rr_mpeg1v_state_save(const mpeg1v *v, uint8_t *out) {
    rr_m1v_head head;
    size_t ys = v->seq ? (size_t)v->mbw * 16 * v->mbh * 16 : 0;
    if (ys > RR_DVC_PICTURE || v->len > RR_DVC_VIDEO_STREAM) return 0;
    memset(out, 0, rr_mpeg1v_state_size());
    memset(&head, 0, sizeof head);
    head.seq = v->seq; head.width = v->width; head.height = v->height; head.mbw = v->mbw; head.mbh = v->mbh;
    head.older = v->older; head.newer = v->newer; head.shown = v->shown; head.time_code = v->time_code; head.len = (uint32_t)v->len; head.rate = v->rate;
    memcpy(head.intra_q, v->intra_q, 64);
    memcpy(head.inter_q, v->inter_q, 64);
    for (int i = 0; i < 3; i++) {
        head.type[i] = v->pic[i].type; head.temporal[i] = v->pic[i].temporal; head.tc[i] = v->pic[i].time_code;
        if (ys) memcpy(out + sizeof head + i * (size_t)RR_DVC_PICTURE_I420, v->pic[i].y, ys + ys / 2);
    }
    memcpy(out, &head, sizeof head);
    if (v->len) memcpy(out + sizeof head + 3 * (size_t)RR_DVC_PICTURE_I420, v->buf, v->len);
    return 1;
}

int rr_mpeg1v_state_load(mpeg1v *v, const uint8_t *in) {
    rr_m1v_head head;
    size_t ys;
    memcpy(&head, in, sizeof head);
    if (head.len > RR_DVC_VIDEO_STREAM || (head.seq && (head.mbw < 1 || head.mbw > RR_DVC_MAX_MB_W || head.mbh < 1 || head.mbh > RR_DVC_MAX_MB_H))) return 0;
    v->len = 0;
    if (head.seq) {
        if (!v->seq || v->mbw != head.mbw || v->mbh != head.mbh) {
            v->mbw = head.mbw; v->mbh = head.mbh;
            if (!alloc_pictures(v)) return 0;
        }
        ys = (size_t)head.mbw * 16 * head.mbh * 16;
        for (int i = 0; i < 3; i++) memcpy(v->pic[i].y, in + sizeof head + i * (size_t)RR_DVC_PICTURE_I420, ys + ys / 2);
    }
    if (!mpeg1v_push(v, in + sizeof head + 3 * (size_t)RR_DVC_PICTURE_I420, head.len)) return 0;
    v->seq = head.seq; v->width = head.width; v->height = head.height; v->mbw = head.mbw; v->mbh = head.mbh;
    v->older = head.older; v->newer = head.newer; v->shown = head.shown; v->time_code = head.time_code; v->rate = head.rate;
    memcpy(v->intra_q, head.intra_q, 64);
    memcpy(v->inter_q, head.inter_q, 64);
    for (int i = 0; i < 3; i++) { v->pic[i].type = head.type[i]; v->pic[i].temporal = head.temporal[i]; v->pic[i].time_code = head.tc[i]; }
    return 1;
}
