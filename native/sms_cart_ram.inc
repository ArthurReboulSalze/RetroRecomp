/* The Sega mapper's cartridge RAM of the Master System and the Game Gear (MIT, Retro-Recomp): two 16 KiB banks that $FFFC switches
 * into $8000-$BFFF (bit 3: RAM answers there instead of the third ROM slot; bit 2: which bank). The converter puts this text in the
 * generated glue before the bus (core.cartridge_ram_bus), so the native bodies, the counted fallback and the reference all see it.
 * Code run from that window while the RAM answers is not the ROM's: the banked loop sends it to the counted fallback.
 * A Codemasters cartridge has no register at $FFFC, so its RAM never answers (that mapper's own on-cartridge RAM is not modelled).
 * The save file is the player's (hostkit/adapters/rrhk_sms.c, native/cart_save.c); a headless run never reads or writes one. */
#define RR_CART_RAM_BYTES 0x8000u
static uint8_t rr_cart_ram[RR_CART_RAM_BYTES];
static uint8_t rr_cart_control;      /* the last value written to $FFFC */
static bool rr_cart_mapped;          /* bit 3 of it */
static bool rr_cart_used;            /* the program switched the RAM in once, or a save was loaded: there is something to keep */

static void rr_cart_set_control(uint8_t value) {
    rr_cart_control = value;
    rr_cart_mapped = (value & 0x08u) != 0;
    if (rr_cart_mapped) rr_cart_used = true;
}
static inline uint32_t rr_cart_at(uint16_t address) {
    return ((rr_cart_control & 0x04u) ? 0x4000u : 0u) + (address & 0x3FFFu);
}
uint8_t *smsrecomp_cart_ram(void) { return rr_cart_ram; }
bool smsrecomp_cart_used(void) { return rr_cart_used; }
void smsrecomp_cart_set_used(bool used) { rr_cart_used = used; }
