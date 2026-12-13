/* See konami_layers.h for the sources and the licences. */
#include "konami_layers.h"

uint8_t konami_mixer[16];
int konami_layer_base[3], konami_sprite_base;
static int back_base;
static int layer_priority[3];                                   /* sorted: the lowest layer first */

uint32_t konami_sprite_mask(int priority)
{
    if (priority <= layer_priority[2]) return 0;
    if (priority <= layer_priority[1]) return 0xf0;
    if (priority <= layer_priority[0]) return 0xf0 | 0xcc;
    return 0xf0 | 0xcc | 0xaa;
}

/* What the 053251 makes of its registers, then the layers from the lowest to the highest: the largest number is the lowest. */
void konami_draw_layers(const k052109 *tiles, const mixer_wiring *wiring, int first, int last)
{
    const int width = M.type->width, left = M.type->left, extent = 2 * left + width;
    const int bases[5] = {32 * (konami_mixer[9] & 3), 32 * (konami_mixer[9] >> 2 & 3), 32 * (konami_mixer[9] >> 4 & 3), 16 * (konami_mixer[10] & 7), 16 * (konami_mixer[10] >> 3 & 7)};
    int layer[3];
    back_base = bases[wiring->back]; konami_sprite_base = bases[wiring->sprites];
    for (int n = 0; n < 3; n++) { konami_layer_base[n] = bases[wiring->layer[n]]; layer[n] = n; layer_priority[n] = konami_mixer[wiring->layer[n]]; }
    for (int a = 0; a < 2; a++)
        for (int b = a + 1; b < 3; b++)
            if (layer_priority[a] < layer_priority[b]) {
                const int l = layer[a], p = layer_priority[a];
                layer[a] = layer[b]; layer_priority[a] = layer_priority[b]; layer[b] = l; layer_priority[b] = p;
            }
    for (int y = first; y <= last; y++) {
        uint16_t line[KONAMI_MAX_WIDTH], *out = M.indexed + (y - TOP_LINE) * width;
        uint8_t *order = M.order + (y - TOP_LINE) * width;
        for (int x = 0; x < width; x++) { out[x] = (uint16_t)(16 * back_base + wiring->back_pen); order[x] = 0; }
        for (int step = 0; step < 3; step++) {
            k052109_line(tiles, layer[step], y, left, width, extent, line);
            const int opaque = wiring->opaque && step == 0;
            for (int x = 0; x < width; x++)
                if (opaque || !(line[x] & K052109_CLEAR)) { out[x] = line[x] & 0x7fff; order[x] |= (uint8_t)(1 << step); }
        }
    }
}

/* Once a frame, when its last line is drawn. */
void konami_color(const float dim[8])
{
    static uint32_t table[3 * 2048];
    static const float group[3] = {1.0f, 0.6f, 1.0f / 0.6f};
    for (int g = 0; g < 3; g++) {
        for (int block = 0; block < 8; block++) {
            uint32_t level[32];
            konami_levels(group[g] * dim[block], level);
            for (int n = 0; n < 256; n++) {
                const int entry = block * 256 + n;
                const unsigned raw = konami_big(M.palette + 2 * entry);
                table[2048 * g + entry] = level[raw & 31] << 16 | level[raw >> 5 & 31] << 8 | level[raw >> 10 & 31];
            }
        }
    }
    for (int i = 0; i < M.type->width * KONAMI_HEIGHT; i++) M.rgb[i] = table[M.indexed[i]];
}
