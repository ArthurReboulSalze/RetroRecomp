/* Authored protocol and real peripheral bridge fixtures; no ROM required. */
#include <stdlib.h>
#include <string.h>
#include "retro_console16.h"
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
#if RR16_MD
#include "video/genesis_machine.h"
GenesisMachine g_machine;
int rr16_visible_width(void) { return (g_machine.vdp.reg[12] & 1) ? 320 : 256; }
int rr16_visible_height(void) { return (g_machine.vdp.reg[1] & 8) ? 240 : 224; }
int rr16_raster_height(void) { return rr16_visible_height(); }
#else
#include "snes/snes.h"
#include "snes/ppu.h"
#include "snes/joypad.h"
static Snes machine;
static Ppu ppu;
Snes *g_snes = &machine;
Ppu *g_ppu = &ppu;
/* The backend's default 256x224 picture; the gun bridge only bounds-checks. */
int rr16_visible_width(void) { return 256; }
int rr16_visible_height(void) { return 224; }
int rr16_raster_height(void) { return 224; }

static uint32_t shifted(unsigned bits) {
    uint32_t word = 0;
    for (unsigned n = 0; n < bits; ++n) word = (word << 1) | (joypad_read_port(g_snes, 1) & 1u);
    return word;
}
static void latch_pulse(void) { joypad_write_strobe(g_snes, 1); joypad_write_strobe(g_snes, 0); }

/* Two chained Justifiers through the pinned controller ports: the serial word, the automatic read, which gun sees the beam, the
 * second gun, off-screen aim and the saved state. */
static void justifier_checks(void) {
    const Rr16GunInput first = {.x = 100, .y = 80, .fire = true}, second = {.x = 30, .y = 40, .player = 1};
    rr16_gun_reset(); joypad_reset_state(); joypad_write_iobit(g_snes, 0xff);
    rr16_gun_input(first); rr16_gun_input(second);
    joypad_write_strobe(g_snes, 1);
    CHECK((joypad_read_port(g_snes, 1) & 1u) == 0 && (joypad_read_port(g_snes, 1) & 1u) == 0);   /* first bit, held */
    joypad_write_strobe(g_snes, 0);                      /* the pulse hands the sensor to the second gun */
    CHECK(shifted(32) == 0x000e5588u);                   /* identifier, gun 1 trigger, "gun 1 had the sensor" */
    CHECK(shifted(4) == 0xfu);                           /* ones after the thirty-second bit */
    latch_pulse();
    CHECK(shifted(32) == 0x000e5580u);                   /* the sensor is back on gun 1 */
    rr16_gun_input((Rr16GunInput){.x = 100, .y = 80, .start = true});
    rr16_gun_input((Rr16GunInput){.x = 30, .y = 40, .fire = true, .start = true, .player = 1});
    latch_pulse();
    CHECK(shifted(32) == 0x000e5578u);                   /* gun 2 trigger, both Start buttons */
    /* The automatic read is a latch pulse of its own: identifier in $421A/B, the serial stream continues at bit 17. */
    joypad_auto_read(g_snes);
    CHECK(joypad_auto_read_reg_addr(g_snes, 0x421a) == 0x0e && joypad_auto_read_reg_addr(g_snes, 0x421b) == 0x00);
    CHECK(shifted(16) == 0x5570u);
    CHECK(joypad_auto_read_reg_addr(g_snes, 0x421e) == 0);

    /* Gun 1 sees the beam first after a reset; each pulse changes guns. No trigger is needed. */
    rr16_gun_reset(); joypad_reset_state(); joypad_write_iobit(g_snes, 0xff);
    rr16_gun_input((Rr16GunInput){.x = 100, .y = 80}); rr16_gun_input(second);
    g_ppu->countersLatched = false; g_snes->ppuLatch = false;
    rr16_justifier_beam(122 * 4, 81, 4); CHECK(!g_ppu->countersLatched);        /* WRIO gate */
    g_snes->ppuLatch = true;
    rr16_justifier_beam(122 * 4, 80, 4); CHECK(!g_ppu->countersLatched);        /* another line */
    rr16_justifier_beam(52 * 4, 41, 4); CHECK(!g_ppu->countersLatched);         /* gun 2 is not sensing */
    rr16_justifier_beam(122 * 4, 81, 4);
    CHECK(g_ppu->countersLatched && g_ppu->hCount == 122 && g_ppu->vCount == 81);
    g_snes->vPos = 81; g_snes->hPos = 122 * 4; CHECK(joypad_read_iobit() == 0x40);
    g_snes->hPos = 123 * 4; CHECK(joypad_read_iobit() == 0xc0);
    unsigned char saved[256];
    const size_t size = rr16_gun_state_save(NULL, 0);
    CHECK(size <= sizeof saved && rr16_gun_state_save(saved, sizeof saved) == size);
    uint64_t before[RR16_GUN_DIGEST_FIELDS], after[RR16_GUN_DIGEST_FIELDS];
    const size_t fields = rr16_gun_digest_fields(before, RR16_GUN_DIGEST_FIELDS);
    CHECK(fields > 0 && fields <= RR16_GUN_DIGEST_FIELDS && !rr16_gun_digest_fields(after, 1));
    latch_pulse();
    CHECK(rr16_gun_digest_fields(after, RR16_GUN_DIGEST_FIELDS) == fields && memcmp(before, after, fields * sizeof *before));
    g_ppu->countersLatched = false;
    rr16_justifier_beam(122 * 4, 81, 4); CHECK(!g_ppu->countersLatched);
    rr16_justifier_beam(52 * 4, 41, 4);
    CHECK(g_ppu->countersLatched && g_ppu->hCount == 52 && g_ppu->vCount == 41);
    CHECK(rr16_gun_state_load(saved, size));             /* back to gun 1 */
    CHECK(rr16_gun_digest_fields(after, RR16_GUN_DIGEST_FIELDS) == fields && !memcmp(before, after, fields * sizeof *before));
    g_ppu->countersLatched = false;
    rr16_justifier_beam(122 * 4, 81, 4); CHECK(g_ppu->countersLatched);
    /* A gun aimed off the screen sees nothing, so the game reads a shot with no latch. */
    rr16_gun_input((Rr16GunInput){.x = -1, .y = 80, .fire = true});
    g_ppu->countersLatched = false;
    rr16_justifier_beam(0, 81, 1364); CHECK(!g_ppu->countersLatched);
}
#endif
int main(void) {
    Rr16GunInput in = {.x = 100, .y = 80};
    CHECK(rr_md_gun_port(RR_GUN_MENACER, &in, NULL, 0, 0x80, false) == 0x40);
    in.fire = in.aux = in.secondary = in.start = true;
    CHECK(rr_md_gun_port(RR_GUN_MENACER, &in, NULL, 0, 0x80, false) == 0x4f);
    CHECK(rr_md_gun_port(RR_GUN_MENACER, &in, NULL, 0, 0x80, true) == 0x0f);
    CHECK(rr_md_gun_port(RR_GUN_MENACER, &in, NULL, 0x10, 0x90, false) == 0x5f);
    CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &in, NULL, 0x40, 0xc0, false) == 0x70);
    CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &in, NULL, 0, 0x80, false) == 0x70);
    CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &in, NULL, 0x20, 0xa0, false) == 0x73);
    in.fire = in.start = false;
    CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &in, NULL, 0, 0x80, false) == 0x73);
    /* The second Justifier: its buttons answer only while the game drives TR high; never aimed, as unplugged. */
    {
        Rr16GunInput one = {.x = 100, .y = 80, .fire = true};
        Rr16GunInput two = {.x = 200, .y = 90, .start = true};
        CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &one, &two, 0, 0x80, false) == 0x72);    /* first gun: trigger */
        CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &one, &two, 0x20, 0xa0, false) == 0x71); /* second gun: Start */
        CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &one, NULL, 0x20, 0xa0, false) == 0x73); /* unplugged */
        Rr16GunInput idle = {.x = -1, .y = -1, .offscreen = true};
        CHECK(rr_md_gun_port(RR_GUN_JUSTIFIER, &one, &idle, 0x20, 0xa0, false) == 0x73); /* never aimed: the same */
    }
    CHECK(rr_md_gun_hcounter(296,256,0,false) == 0xe9);
    CHECK(rr_md_gun_hcounter(294,256,0,false) == 0x93);
    CHECK(rr_md_gun_hcounter(366,320,0,false) == 0xe5);
    CHECK(rr_md_gun_hcounter(364,320,0,false) == 0xb6);
    CHECK(rr_md_gun_hcounter(160,320,0x52,true) == 154);
    RrMenacer receiver = {0};
    in = (Rr16GunInput){.fire=true, .start=true};
    rr_menacer_write(&receiver, &in, 0x00, 0x40);
    rr_menacer_write(&receiver, &in, 0x40, 0x40);
    CHECK(receiver.buttons == 0); /* T2 identifies the gun while pad Start is held. */
    rr_menacer_write(&receiver, &in, 0xff, 0xb0);
    rr_menacer_write(&receiver, &in, 0xdf, 0xb0);
    CHECK(receiver.buttons == 10);
    in.fire = in.start = false;
    rr_menacer_write(&receiver, &in, 0xff, 0xb0);
    rr_menacer_write(&receiver, &in, 0xcf, 0xb0);
    CHECK(receiver.buttons == 10); /* Short reset retains acquired buttons. */
    rr_menacer_write(&receiver, &in, 0xff, 0xb0);
    rr_menacer_write(&receiver, &in, 0xdf, 0xb0);
    CHECK(receiver.buttons == 0);
    RrScope scope = {0}; in = (Rr16GunInput){.fire=true};
    rr_scope_input(&scope,in); CHECK(rr_scope_latch(&scope) == 0x80ff);
    CHECK(rr_scope_latch(&scope) == 0x00ff); /* one-shot held trigger */
    in.aux=true; rr_scope_input(&scope,in); CHECK(rr_scope_latch(&scope) == 0x40ff);
    in.turbo=true; rr_scope_input(&scope,in); CHECK(rr_scope_latch(&scope) == 0xe0ff);
    CHECK(rr_scope_latch(&scope) == 0xe0ff); /* physical turbo held */
    in=(Rr16GunInput){.pause=true,.offscreen=true}; rr_scope_input(&scope,in);
    CHECK(rr_scope_latch(&scope) == 0x30ff); CHECK(rr_scope_latch(&scope) == 0x20ff);
    in=(Rr16GunInput){.fire=true}; rr_scope_input(&scope,in);
    rr_scope_strobe(&scope,1); CHECK(rr_scope_serial(&scope) == 1);
    rr_scope_strobe(&scope,0);
    unsigned packet=0; for(int n=0;n<16;++n) packet=(packet<<1)|rr_scope_serial(&scope);
    CHECK(packet == 0x80ff); CHECK(rr_scope_serial(&scope)==1);
    rr16_gun_reset();
#if RR16_MD
    CHECK(!rr16_md_instruction_busy()); rr16_md_instruction(true);
    CHECK(rr16_md_instruction_busy()); rr16_md_instruction(false);
    CHECK(!rr16_md_instruction_busy());
    if (RR16_GUN == 0) {
        rr16_md_instruction(true); rr16_gun_reset();
        CHECK(!rr16_md_instruction_busy());
        printf("{\"kind\":0,\"checks\":%u,\"passed\":true}\n", checks);
        return 0;
    }
    if (RR16_GUN==1) {
        rr16_gun_input((Rr16GunInput){.x=100,.y=80,.start=true});
        rr16_md_gun_io_write(0,0x40);
        CHECK(rr16_md_gun_read(0,0x40)==0);
        rr16_md_gun_io_write(0x40,0x40);
        CHECK(rr16_md_gun_read(0x40,0x40)==0x40);
        rr16_md_gun_io_write(0xff,0xb0); rr16_md_gun_io_write(0xdf,0xb0);
        CHECK(rr16_md_gun_read(0xdf,0xb0)==0x58);
        rr16_gun_input((Rr16GunInput){.x=100,.y=80});
        CHECK(rr16_md_gun_read(0xdf,0xb0)==0x58);
        rr16_md_gun_io_write(0xff,0xb0); rr16_md_gun_io_write(0xdf,0xb0);
        CHECK(rr16_md_gun_read(0xdf,0xb0)==0x50);
        rr16_gun_reset();
    }
    memset(&g_machine,0,sizeof g_machine);
    g_machine.vdp.reg[12]=1; g_machine.vdp.reg[11]=8; g_machine.bus.io_ctrl[1]=0x80;
    in=(Rr16GunInput){.x=160,.y=80,.fire=true}; rr16_gun_input(in);
    rr16_md_gun_line(79+RR16_GUN_Y_OFFSET); CHECK(!rr16_md_gun_pending());
    rr16_md_gun_line(80+RR16_GUN_Y_OFFSET); CHECK(rr16_md_gun_pending());
    CHECK(rr16_md_gun_hv(0x1234)==0x1234); /* no M3 latch outside IRQ */
    rr16_md_gun_irq_begin(); CHECK(!rr16_md_gun_pending());
    unsigned expected=((80+RR16_GUN_Y_OFFSET)<<8)|rr_md_gun_hcounter(160,320,RR16_GUN_X_OFFSET,RR16_GUN==1);
    CHECK(rr16_md_gun_hv(0x1234)==expected);
    rr16_md_gun_irq_end(); CHECK(rr16_md_gun_hv(0x1234)==0x1234);
    g_machine.vdp.reg[0]=2; CHECK(rr16_md_gun_hv(0x1234)==expected);
    rr16_gun_reset(); in.offscreen=true; rr16_gun_input(in);
    rr16_md_gun_line(80+RR16_GUN_Y_OFFSET); CHECK(!rr16_md_gun_pending());
    in.offscreen=false; rr16_gun_input(in); g_machine.bus.io_ctrl[1]=0xc0;
    rr16_md_gun_line(80+RR16_GUN_Y_OFFSET); CHECK(!rr16_md_gun_pending());
    if(RR16_GUN==2) {
        g_machine.bus.io_ctrl[1]=0xa0; g_machine.bus.io_data[1]=0x20;
        rr16_md_gun_line(80); CHECK(!rr16_md_gun_pending());
        /* Aimed, the second gun answers the same selection with its own aim; the first one's aim then lights nothing. */
        rr16_gun_reset(); rr16_gun_input((Rr16GunInput){.x=40,.y=60});
        rr16_gun_input((Rr16GunInput){.x=200,.y=120,.fire=true,.player=1});
        rr16_md_gun_line(60+RR16_GUN_Y_OFFSET); CHECK(!rr16_md_gun_pending());
        rr16_md_gun_line(120+RR16_GUN_Y_OFFSET); CHECK(rr16_md_gun_pending());
        rr16_md_gun_irq_begin();
        CHECK(rr16_md_gun_hv(0x1234)==(((120+RR16_GUN_Y_OFFSET)<<8)|rr_md_gun_hcounter(200,320,RR16_GUN_X_OFFSET,false)));
        rr16_md_gun_irq_end();
        CHECK(rr16_md_gun_read(0x20,0xa0)==0x72);   /* its trigger, TR driven */
        /* Its aim and buttons travel in a state: the same answers after a round trip. */
        size_t size=rr16_gun_state_save(NULL,0); unsigned char *state=malloc(size);
        CHECK(rr16_gun_state_save(state,size)==size);
        rr16_gun_reset();
        CHECK(rr16_gun_state_load(state,size)); free(state);
        rr16_md_gun_line(120+RR16_GUN_Y_OFFSET); CHECK(rr16_md_gun_pending());
        CHECK(rr16_md_gun_read(0x20,0xa0)==0x72);
        /* Bit 4 silences the sensor of either gun. */
        rr16_md_gun_irq_begin(); rr16_md_gun_irq_end();
        g_machine.bus.io_ctrl[1]=0xb0; g_machine.bus.io_data[1]=0x30;
        rr16_md_gun_line(120+RR16_GUN_Y_OFFSET); CHECK(!rr16_md_gun_pending());
        rr16_gun_reset();
    }
    /* The host reserves 240 rows even in V28. The sensor must use the actual
     * display height, so a shot beyond row 223 cannot latch the blank border. */
    for (unsigned v30 = 0; v30 < 2; ++v30) {
        memset(&g_machine,0,sizeof g_machine);
        g_machine.vdp.reg[1]=v30 ? 8 : 0;
        g_machine.vdp.reg[12]=1; g_machine.vdp.reg[11]=8;
        g_machine.bus.io_ctrl[1]=0x80;
        int height=v30 ? 240 : 224;
        rr16_gun_reset();
        rr16_gun_input((Rr16GunInput){.x=100,.y=height-1,.fire=true});
        rr16_md_gun_line(height-1); CHECK(rr16_md_gun_pending());
        rr16_gun_reset();
        rr16_gun_input((Rr16GunInput){.x=100,.y=height,.fire=true});
        rr16_md_gun_line(height); CHECK(!rr16_md_gun_pending());
    }
#else
    if (RR16_GUN == RR_GUN_JUSTIFIER) {
        justifier_checks();
        printf("{\"kind\":%d,\"console\":\"snes\",\"checks\":%u,\"passed\":true}\n", RR16_GUN, checks);
        return 0;
    }
    joypad_reset_state(); joypad_write_iobit(g_snes,0xff);
    in=(Rr16GunInput){.x=100,.y=80,.fire=true}; rr16_gun_input(in);
    joypad_write_strobe(g_snes,1); joypad_write_strobe(g_snes,0);
    packet=0; for(int n=0;n<16;++n) packet=(packet<<1)|(joypad_read_port(g_snes,1)&1);
    CHECK(packet==0x80ff); CHECK(joypad_read_port(g_snes,1)==1);
    rr16_gun_reset(); rr16_gun_input(in); joypad_auto_read(g_snes);
    CHECK(joypad_auto_read_reg_addr(g_snes,0x421a)==0xff);
    CHECK(joypad_auto_read_reg_addr(g_snes,0x421b)==0x80);
    CHECK(joypad_read_port(g_snes,1)==1);
    joypad_auto_read(g_snes); CHECK(joypad_auto_read_reg_addr(g_snes,0x421b)==0);
    /* The counters a known aim latches, pinned: (100, 80) is dot 140 of line 81. */
    g_snes->ppuLatch=false; rr16_scope_beam(559,81,8); CHECK(!g_ppu->countersLatched);
    g_snes->ppuLatch=true; rr16_scope_beam(559,80,8); CHECK(!g_ppu->countersLatched);
    rr16_scope_beam(551,81,8); CHECK(!g_ppu->countersLatched);
    g_ppu->hCountSecond=g_ppu->vCountSecond=true;
    rr16_scope_beam(559,81,8); CHECK(g_ppu->countersLatched);
    CHECK(g_ppu->hCount==140 && g_ppu->vCount==81);
    CHECK(g_ppu->hCountSecond && g_ppu->vCountSecond);
    g_snes->vPos=81; g_snes->hPos=560;
    CHECK(joypad_read_iobit()==0x40);
    g_snes->hPos=568; CHECK(joypad_read_iobit()==0xc0);
    /* A cartridge's offsets (T2: -3, -8), the top lines clamped to line 0, the right edge, and a gun off the picture. */
    {
        unsigned h = 0, v = 0;
        const Rr16GunInput aim = {.x=100,.y=80}, top = {.x=0,.y=3}, edge = {.x=255,.y=223}, away = {.x=-1,.y=80,.offscreen=true};
        CHECK(rr_scope_target(&aim,-3,-8,&h,&v) && h==137 && v==73);
        CHECK(rr_scope_target(&top,-3,-8,&h,&v) && h==37 && v==0);
        CHECK(rr_scope_target(&edge,0,0,&h,&v) && h==295 && v==224);
        CHECK(!rr_scope_target(&away,0,0,&h,&v));
    }
    rr16_gun_input((Rr16GunInput){.x=-1,.y=80,.fire=true,.aux=true,.offscreen=true}); g_ppu->countersLatched=false;
    rr16_scope_beam(0,81,1360); CHECK(!g_ppu->countersLatched);
    joypad_auto_read(g_snes); CHECK(joypad_auto_read_reg_addr(g_snes,0x421b)==0x42);
#endif
    printf("{\"kind\":%d,\"checks\":%u,\"passed\":true}\n",RR16_GUN,checks);
    return 0;
}
