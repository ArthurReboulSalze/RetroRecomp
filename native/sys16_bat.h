/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * Excite League and Super League: the port of a player, made of three switches with positions: 0 to 5 for the bunt, 0 to 3 for the power, 0 to 5 for the swing. Adapted from
 * the input ports and exctleag_table of MAME's src/mame/sega/segas16b.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091. */
#ifndef SYS16_BAT_H
#define SYS16_BAT_H
#include <stdint.h>

static inline uint8_t sys16_bat_port(unsigned bunt, unsigned power, unsigned swing)
{
    static const uint8_t code[6] = {7, 6, 4, 5, 1, 3};
    return (uint8_t)(code[bunt > 5 ? 5 : bunt] | (code[power > 3 ? 3 : power] & 3) << 3 | code[swing > 5 ? 5 : swing] << 5);
}
#endif
