/* Where the console's picture stands on a television's screen, for our window's Aspect ratio and Overscan crop rows: PSXRecomp's gpu.c includes this at its end
 * (retrorecomp/psxr_engine.py, FIXES) and it only reads that file's display registers. Original RetroRecomp code; as a part of that file it is under the
 * engine's terms (licenses/psxrecomp.md). The timings are PSX-SPX's: a line's picture is 2,560 clocks of the GPU in every horizontal resolution (256 dots of 10
 * clocks to 640 of 4), from clock 0x260 on; a television shows about 2,800 of the line, 120 more on each side, and 240 rows (NTSC) or 288 (PAL). */
#ifndef PSXR_DISPLAY_H
#define PSXR_DISPLAY_H
/* place: the clocks of a dot; the dots before the picture in the line shown, and the line's; the rows above it in the field shown, and the field's; 1 for PAL;
 * 2 when each row is two (an interlaced picture), else 1. */
void rr_display_place(int place[7]) {
    static const int clocks[4] = {10, 8, 5, 4};
    const int dot = hres2 ? 7 : clocks[hres1 & 3], first = 0x260 - 120, twice = vres ? 2 : 1, width = (int)gpu_h_display_width();
    const PsxDisplayVerticalLayout rows = psx_display_vertical_layout(video_mode != 0, v_display_y1, v_display_y2);
    int left = h_display_x2 > h_display_x1 ? ((int)h_display_x1 - first) / dot : 120 / dot, line = 2800 / dot;
    if (line < width) line = width;
    if (left > line - width) left = line - width;
    if (left < 0) left = 0;
    place[0] = dot;
    place[1] = left;
    place[2] = line;
    place[3] = rows.valid ? (int)rows.canvas_origin_y * twice : 0;
    place[4] = (video_mode ? 288 : 240) * twice;
    place[5] = video_mode != 0;
    place[6] = twice;
}
#endif
