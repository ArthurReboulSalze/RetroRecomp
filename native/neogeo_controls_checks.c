/* ROM-free keyboard/MVS wiring checks through the production host kit: its input
 * module and the Neo Geo adapter, in one translation unit with a mock keyboard. */
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <assert.h>
static Uint8 mock_keys[SDL_NUM_SCANCODES];
static const Uint8 *mock_keyboard(int *size) {if(size)*size=SDL_NUM_SCANCODES;return mock_keys;}
#define SDL_GetKeyboardState mock_keyboard
#include "hostkit/shell/rrhk_input.c"
#include "hostkit/adapters/rrhk_ng.c"
#include "neogeo_input.h"
#define RRHK_STUBS_LINK_RETRO_MENU 1     /* this check links retro_menu.c */
#include "hostkit_shell_stubs.h"  /* tools/: the rest of the shell, shared with the autofire check */
static uint32_t test_pixels[320*224];
RrNgFixMask rr_ng_fix_mask;   /* the adapter's view reads the detector the engine owns */
bool rr16_init(bool h) {(void)h;return true;}
void rr16_reset(void) {}
bool rr16_frame(uint16_t a,uint16_t b) {(void)a;(void)b;return true;}
const uint32_t *rr16_pixels(void) {return test_pixels;}
uint64_t rr16_interpreted(void) {return 0;}
uint64_t rr16_native_entries(void) {return 0;}
uint64_t rr16_audio_interpreted(void) {return 0;}
const char *rr16_audio_cpu(void) {return "Z80";}
size_t rr16_audio(int16_t *p,size_t n) {(void)p;(void)n;return 0;}
void rr16_pause(bool p) {(void)p;}
bool rr16_state_path(wchar_t *p,size_t n) {(void)p;(void)n;return false;}
bool rr16_state_ready(void) {return true;}
bool rr16_state_file(const wchar_t *p,bool l) {(void)p;(void)l;return false;}
int rr16_visible_width(void) {return 320;}
int rr16_visible_height(void) {return 224;}
int rr16_raster_height(void) {return 224;}
void rr16_gun_input(Rr16GunInput input) {(void)input;}
uint64_t rr16_input_frame(void) {return 0;}
unsigned rr16_host_frame_limit(void) {return 0;}
void rr16_host_test_tick(void *w,void *r) {(void)w;(void)r;}
void rr_ng_ui_test_present(void *r) {(void)r;}
void rr_ng_audio_queue_probe(int playing,unsigned bytes,unsigned rate,unsigned period) {(void)playing;(void)bytes;(void)rate;(void)period;}
void rr_ng_host_timing(double seconds) {(void)seconds;}
bool rr_ng_performance_enabled(void) {return false;}
void rr_ng_host_cost(double busy_ms,double present_ms) {(void)busy_ms;(void)present_ms;}
static bool test_enhanced;
bool rr_ng_enhanced(void) {return test_enhanced;}
bool rr_ng_aes(void) {return false;}
bool rr_ng_aes_available(void) {return true;}
bool rr_ng_home(void) {return false;}
bool rr_ng_home_available(void) {return false;}
bool rr_ng_arcade_only(void) {return false;}
bool rr_ng_boot_video_hidden(void) {return false;}
bool rr_ng_request_mode_restart(void) {return true;}
void rr_ng_set_enhanced(bool enabled) {test_enhanced=enabled;}
uint32_t rr_ng_frame_index(void) {return 0;}
void rr_ng_test_json(FILE *file,const char *text) {fprintf(file,"\"%s\"",text?text:"");}
/* The adapter names these services of the shell; this check never runs the loop or the menus. */
int rrhk_main(const RrhkMachine *machine,const char *title,int scale) {(void)machine;(void)title;(void)scale;return 0;}
void rrhk_option_row(RrhkOptionRows *rows,int key,const char *format,const char *value) {(void)rows;(void)key;(void)format;(void)value;}
void rrhk_menu_line(const RrhkMenuCtx *ctx,int y,const char *text) {(void)ctx;(void)y;(void)text;}
void rrhk_help_fkey(RrhkHelp *help,int number,int how,const char *text,const char *state) {(void)help;(void)number;(void)how;(void)text;(void)state;}
const RrhkPage rrhk_pointer_page={0};
/* The Neo Geo's multiplayer hooks the adapter names; no session runs here. */
size_t rr_ng_snap_bound(void) {return 0;}
size_t rr_ng_snap_save(void *buffer,size_t capacity) {(void)buffer;(void)capacity;return 0;}
bool rr_ng_snap_load(const void *buffer,size_t size) {(void)buffer;(void)size;return false;}
uint64_t rr_ng_digest(void) {return 0;}
void rr_ng_side_effects(bool allowed) {(void)allowed;}
void rr_ng_session_clock(uint64_t clock) {(void)clock;}
size_t rr_ng_session_save(void *out,size_t capacity) {(void)out;(void)capacity;return 0;}
bool rr_ng_persist_held(void) {return false;}
bool rr_ng_persist_aside(void) {return false;}
bool rr_ng_session_save_put(const void *in,size_t size) {(void)in;(void)size;return false;}
bool rr_ng_session_save_commit(void) {return false;}

int main(void) {
    SDL_SetMainReady();assert(!SDL_Init(SDL_INIT_VIDEO|SDL_INIT_GAMECONTROLLER));rrhk_bind(rrhk_adapter());rrhk_load_bindings();
    const uint16_t expected[10]={16,32,64,128,256,512,1,2,4,8};unsigned checked=0;
    /* S D F / E R T by position since 1.7.6 */
    assert(!strcmp(rr_keyboard_name(rrhk.keys[0][A]),"S"));
    assert(!strcmp(rr_keyboard_name(rrhk.keys[0][B]),"D"));
    for(int p=0;p<2;++p)for(int a=0;a<10;++a) {
        memset(mock_keys,0,sizeof mock_keys);mock_keys[rrhk.keys[p][a]]=1;
        assert(rrhk_pad_word(p,0)==expected[a]);assert(rrhk_pad_word(!p,0)==0);++checked;
    }
    /* Enter is Start; either Shift inserts the coin unless the other Shift
     * has a binding of its own, for any player. */
    memset(mock_keys,0,sizeof mock_keys);
    assert(rrhk.keys[0][START]==SDL_SCANCODE_RETURN && rrhk.keys[0][COIN]==SDL_SCANCODE_LSHIFT);++checked;
    mock_keys[SDL_SCANCODE_RSHIFT]=1;assert(rrhk_pad_word(0,0)==512);++checked;
    SDL_Scancode d=rrhk.keys[0][D];rrhk.keys[0][D]=SDL_SCANCODE_RSHIFT;assert(rrhk_pad_word(0,0)==128);rrhk.keys[0][D]=d;++checked;
    SDL_Scancode kp0=rrhk.keys[1][COIN];rrhk.keys[1][COIN]=SDL_SCANCODE_RSHIFT;assert(rrhk_pad_word(0,0)==0 && rrhk_pad_word(1,0)==512);rrhk.keys[1][COIN]=kp0;++checked;
    rrhk.keys[0][COIN]=SDL_SCANCODE_RSHIFT;mock_keys[SDL_SCANCODE_RSHIFT]=0;mock_keys[SDL_SCANCODE_LSHIFT]=1;assert(rrhk_pad_word(0,0)==512);++checked;
    mock_keys[SDL_SCANCODE_LSHIFT]=0;mock_keys[SDL_SCANCODE_RSHIFT]=1;
    rrhk.keys[0][COIN]=SDL_SCANCODE_J;assert(rrhk_pad_word(0,0)==0);++checked;
    /* Alt+Enter (D45) is the kit's: neither its Enter (Start) nor its Alt is down for the game until both are up; another key is. */
    rrhk.keys[0][COIN]=SDL_SCANCODE_LALT;
    {SDL_Event e;memset(&e,0,sizeof e);memset(mock_keys,0,sizeof mock_keys);
     e.type=SDL_KEYDOWN;e.key.keysym.scancode=SDL_SCANCODE_RETURN;mock_keys[SDL_SCANCODE_RETURN]=1;
     assert(!rrhk_alt_enter(&e) && rrhk_pad_word(0,0)==256);                                   /* Enter alone is Start */
     e.key.keysym.mod=KMOD_RALT|KMOD_LCTRL;assert(!rrhk_alt_enter(&e));                         /* AltGr */
     mock_keys[SDL_SCANCODE_LALT]=1;mock_keys[rrhk.keys[0][A]]=1;e.key.keysym.mod=KMOD_LALT;
     assert(rrhk_alt_enter(&e) && rrhk_stub_fullscreens==1 && rrhk_pad_word(0,0)==16);
     e.key.repeat=1;assert(rrhk_alt_enter(&e) && rrhk_stub_fullscreens==1);                     /* held: once */
     mock_keys[SDL_SCANCODE_LALT]=0;assert(rrhk_pad_word(0,0)==16);                             /* Alt let go first */
     mock_keys[SDL_SCANCODE_RETURN]=0;assert(rrhk_pad_word(0,0)==16);
     mock_keys[SDL_SCANCODE_RETURN]=1;assert(rrhk_pad_word(0,0)==(16|256));}
    rrhk.keys[0][COIN]=SDL_SCANCODE_LSHIFT;checked+=8;
    for(int p=0;p<2;++p) {
        memset(mock_keys,0,sizeof mock_keys);mock_keys[rrhk.keys[p][UP]]=mock_keys[rrhk.keys[p][DOWN]]=1;
        mock_keys[rrhk.keys[p][LEFT]]=mock_keys[rrhk.keys[p][RIGHT]]=mock_keys[rrhk.keys[p][A]]=1;
        assert(rrhk_pad_word(p,0)==16);++checked;
    }
    assert(rr_ng_start_bits(256,0)==1);assert(rr_ng_start_bits(0,256)==4);
    assert(rr_ng_start_bits(256,256)==5);assert(rr_ng_coin_bits(512,0)==1);
    assert(rr_ng_coin_bits(0,512)==2);assert(rr_ng_coin_bits(512,512)==3);checked+=6;
    assert(!(rr_ng_status_b(0)&0x70));assert(rr_ng_status_b(5)==0x0a);checked+=2;
    assert(rr_ng_host_coin_bits(512,512,0)==3);
    assert(rr_ng_host_coin_bits(512,0,1)==0);
    assert(rr_ng_host_coin_bits(0,512,1)==0);
    assert(rr_ng_status_b(rr_ng_start_bits(256,256))==0x0a);checked+=4;
    /* The Test button: bit 10 of either pad word, MVS only; a held key or a pad button gives it through the pad word. */
    assert(rr_ng_test_bit(1024,0,0)==1);assert(rr_ng_test_bit(0,1024,0)==1);assert(rr_ng_test_bit(1023|256|512,0,0)==0);
    assert(rr_ng_test_bit(1024,1024,1)==0);checked+=4;
    {assert(actions[TEST].bit==1024 && !strcmp(actions[TEST].name,"Test") && actions[TEST].key[0]==SDL_SCANCODE_0);
     memset(mock_keys,0,sizeof mock_keys);mock_keys[SDL_SCANCODE_0]=1;assert(rrhk_pad_word(0,0)==1024);++checked;}
    RrNgBootCover cover={0};uint32_t image[1000]={0};unsigned boot_checks=0;
    assert(rr_ng_boot_cover(&cover,1,false,image,1000));++boot_checks;
    for(unsigned n=0;n<1000;++n)image[n]=0x00ff00;
    assert(rr_ng_boot_cover(&cover,64,false,image,1000));++boot_checks;
    assert(rr_ng_boot_cover(&cover,64,false,image,1000));++boot_checks;
    for(unsigned n=0;n<1000;++n)image[n]=n<900?0xf7f7f7:0;
    assert(!rr_ng_boot_cover(&cover,175,false,image,1000));++boot_checks;
    for(unsigned n=0;n<1000;++n)image[n]=0x00ff00;
    assert(!rr_ng_boot_cover(&cover,176,false,image,1000));++boot_checks;
    cover=(RrNgBootCover){0};
    assert(rr_ng_boot_cover(&cover,239,false,image,1000));++boot_checks;
    assert(!rr_ng_boot_cover(&cover,240,false,image,1000));++boot_checks;
    cover=(RrNgBootCover){0};
    for(unsigned n=0;n<1000;++n)image[n]=n<995?0:0xffffff;
    assert(rr_ng_boot_cover(&cover,8,false,image,1000));++boot_checks;
    cover=(RrNgBootCover){0};
    assert(!rr_ng_boot_cover(&cover,8,true,image,1000));++boot_checks;
    printf("{\"keyboard_and_mvs_wiring_checks\":%u,\"boot_presentation_checks\":%u,\"rom_free\":true}\n",checked,boot_checks);SDL_Quit();return 0;
}
