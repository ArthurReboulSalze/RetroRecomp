/* The two conversions of MAME's corefloat.h that the V60 core uses. Original RetroRecomp code: MIT. */
#pragma once

#include <cstdint>
#include <cstring>

inline float u2f(uint32_t v) { float f; std::memcpy(&f, &v, sizeof(f)); return f; }
inline uint32_t f2u(float f) { uint32_t v; std::memcpy(&v, &f, sizeof(v)); return v; }
