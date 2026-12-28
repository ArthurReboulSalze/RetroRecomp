// Where the pixels of vAmiga's Amiga 1200 picture are, and what its monitor makes of a colour (MIT, ours). vAmiga is only driven and observed.
#pragma once
#include "aga_oracle.h"
using namespace vamiga;
// Column c of vAmiga's line, in super high resolution pixels, is our pixel c + 144 counted from the line's first colour clock. The last ones belong
// to the next line's clocks.
constexpr int SHIFT = 144, FIRST = 138, END = 1814, LINE = 1816;
// From here on Lisa's counter has started again.
constexpr int WRAPPED = 1672;
static u32 texel_of(Oracle &o, u32 rgb) { return (u32)o.amiga->denise.pixelEngine.toTexel(AmigaColor(rgb)); }
static bool same(Oracle &o, u32 theirs, u32 rgb) { // the monitor's colour, asked once for a run of equal pixels
    static u32 last = ~0u, texel;
    if (rgb != last) texel = texel_of(o, last = rgb);
    return theirs == texel;
}
