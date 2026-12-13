/* Alien3's gun limits in a saved EEPROM. Original RetroRecomp code: MIT.
 *
 * With none set, the game's cursor does not follow the gun, and only its test menu sets them. A first start plays that adjustment unseen (HOST_KIT D49), but only while there is
 * no save: a game closed during it, or a save from before it, kept empty limits for ever. A save that holds exactly the game's empty limits gets the ones the
 * adjustment writes. Any other value is the player's and is left alone.
 *
 * The layout, read in saves the game wrote and in its program: 64 words, high byte first; after four words of tag and version, two copies of a block of 30 words.
 * A block is its check word, then 29 words; the four limits (X and Y of gun 1, then of gun 2: the lowest value in the low byte, the highest in the high one) are its
 * words 7 to 10. The check word is the one of the game's own routine (0xA542D of alien3's program), over the 29 words, low byte first. */
#include "sys32_board.h"

enum { BLOCK = 30, FIRST_BLOCK = 4, LIMITS = 7 };
static const uint16_t EMPTY = 0x817f;                       /* lowest 7F, highest 81 */
static const uint16_t SET[4] = {0xff00, 0xff01, 0xff00, 0xff01};  /* X 00 to FF, Y 01 to FF */

static unsigned word(const uint8_t *image, int at) { return (unsigned)image[2 * at] << 8 | image[2 * at + 1]; }
static void put_word(uint8_t *image, int at, unsigned value) { image[2 * at] = (uint8_t)(value >> 8); image[2 * at + 1] = (uint8_t)value; }

static uint32_t shifted(uint32_t value) {
    for (int bit = 0; bit < 8; ++bit) value = value << 1 ^ (value & 0x80000000u ? 0x10210000u : 0);
    return value;
}

static unsigned check_word(const uint8_t *image, int block) {
    uint32_t value = 0xdebdeb00u;
    for (int at = block + 1; at < block + BLOCK; ++at) {
        value = shifted((value & 0xffffff00u) | image[2 * at + 1]);
        value = shifted((value & 0xffffff00u) | image[2 * at]);
    }
    return shifted(value) >> 16;
}

void sys32_eeprom_set_empty_guns(uint8_t *image) {
    for (int block = FIRST_BLOCK; block < FIRST_BLOCK + 2 * BLOCK; block += BLOCK) {
        int empty = check_word(image, block) == word(image, block);      /* a damaged copy is left to the game */
        for (int gun = 0; gun < 4; ++gun) empty = empty && word(image, block + LIMITS + gun) == EMPTY;
        if (!empty) continue;
        for (int gun = 0; gun < 4; ++gun) put_word(image, block + LIMITS + gun, SET[gun]);
        put_word(image, block, check_word(image, block));
    }
}
