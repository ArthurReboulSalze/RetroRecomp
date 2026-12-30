/* Authored checks only: no cartridge, BIOS, gameplay or audible output. */
#undef NDEBUG
#define SDL_MAIN_HANDLED
#include <SDL.h>
#include <assert.h>
#include <stdio.h>
#include <math.h>
static Uint64 now_ms;
static Uint64 fixture_ticks(void) {return now_ms;}
#define SDL_GetTicks64 fixture_ticks
#include "game_options.h"
#include "player_gamepad.c"
static int menu;
static void key(int code, int down) {
    SDL_Event e; memset(&e,0,sizeof e);
    e.type = down ? SDL_KEYDOWN : SDL_KEYUP; e.key.keysym.scancode=(SDL_Scancode)code;
    rr_options_event(&e,&menu,false);
}
static void button(int id, int code, int down) {
    SDL_Event e; memset(&e,0,sizeof e);
    e.type=down?SDL_CONTROLLERBUTTONDOWN:SDL_CONTROLLERBUTTONUP;
    e.cbutton.which=id;e.cbutton.button=(Uint8)code;
    rr_options_event(&e,&menu,false);
}
static void trigger(int id, int axis, int value) {
    SDL_Event e; memset(&e,0,sizeof e);
    e.type=SDL_CONTROLLERAXISMOTION; e.caxis.which=id; e.caxis.axis=(Uint8)axis; e.caxis.value=(Sint16)value;
    rr_options_event(&e,&menu,false);
}
/* F10 is free. 1.9.0: Guide (the Options combination's default) asks the host for its F2 tiles; here the host opens the options
 * page, the page these checks drive. */
static void open_options(void) {
    button(7,SDL_CONTROLLER_BUTTON_GUIDE,1);button(7,SDL_CONTROLLER_BUTTON_GUIDE,0);
    assert(rr_options.menu_request && menu!=RR_OPTIONS_MENU);
    rr_options.menu_request=0;menu=RR_OPTIONS_MENU;
}
static double energy(int mode,double frequency,int rate) {
    int16_t pcm[4096];RrAudioFilter s={0};
    for(int i=0;i<4096;++i)pcm[i]=(int16_t)(20000*sin(6.283185307179586*frequency*i/rate));
    rr_audio_filter(pcm,4096,1,0,rate,mode,&s);
    double e=0;for(int i=1024;i<4096;++i)e+=(double)pcm[i]*pcm[i];return e;
}
static void sound(void) {
    int16_t original[2048],whole[2048],chunks[2048];
    for(int i=0;i<2048;++i)original[i]=(int16_t)(i*173+129);
    for(int mode=0;mode<3;++mode) {
        RrAudioFilter a={0},b={0};
        memcpy(whole,original,sizeof whole);memcpy(chunks,original,sizeof chunks);
        rr_audio_filter(whole,1024,2,0,48000,mode,&a);
        for(int i=0;i<1024;i+=32)rr_audio_filter(chunks+i*2,32,2,0,48000,mode,&b);
        assert(!memcmp(whole,chunks,sizeof whole));
        if(!mode)assert(!memcmp(whole,original,sizeof whole));
    }
    for(int rate=44100;rate<=48000;rate+=3900) {
        assert(energy(1,16000,rate)<energy(0,16000,rate)*.6);
        assert(energy(2,16000,rate)<energy(1,16000,rate)*.6);
        assert(energy(2,1000,rate)>energy(0,1000,rate)*.9);
    }
    float pcm[128];RrAudioFilter f={0};
    for(int i=0;i<64;++i){pcm[2*i]=.5f;pcm[2*i+1]=-.25f;}
    rr_audio_filter(pcm,64,2,1,48000,2,&f);
    for(int i=0;i<64;++i){assert(pcm[2*i]==.5f);assert(pcm[2*i+1]==-.25f);}
    assert(f.ready);rr_audio_filter(pcm,64,2,1,48000,0,&f);assert(!f.ready);
    /* Off preserves even floating point payload bits exactly. */
    uint32_t bits[4]={0x80000000u,0x7fc01234u,0x3f800000u,0xbf800000u},copy[4];
    memcpy(copy,bits,sizeof bits);rr_audio_filter(bits,2,2,1,48000,0,&f);assert(!memcmp(copy,bits,sizeof bits));
}
/* Option rows as a host builds them: one function key, then the shared rows. */
static RrOptionRows fixture_rows(void) {
    RrOptionRows d;d.count=0;
    rr_option_row(&d,SDL_SCANCODE_F3,"F3 Filter: %s",rr_option_filter_name(0));
    rr_option_shared_rows(&d);return d;
}
/* The rows are plain data: a copy made before the original is wiped still reads. */
static void rows_survive_copy(void) {
    RrOptionRows a=fixture_rows(),b;
    memcpy(&b,&a,sizeof a);memset(&a,0xA5,sizeof a);
    assert(b.count==5 && !strcmp(b.text[0],"F3 Filter: Sharp pixels") && !strncmp(b.text[1],"Audio filter: ",14) &&
           !strcmp(b.text[2],"Volume: 100%") && !strcmp(b.text[3],"M Sound: ON") && !strncmp(b.text[4],"Output device: ",15));
}
/* A key on the options page, as a host passes it after rr_options_event. */
static int page_key(const RrOptionRows *d, int code) {
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_KEYDOWN;e.key.keysym.scancode=(SDL_Scancode)code;
    assert(!rr_options_event(&e,&menu,false));
    int result=rr_option_page_event(&e,d);
    e.type=SDL_KEYUP;rr_options_event(&e,&menu,false);return result;
}
/* D44: combinations inside one another, on one pad. A host action is outside the table; Pause of player 1 is on Start. */
static Uint32 host_pads[2][2];
static Uint32 host_pad(int player,int row) {return player<2?host_pads[player][row]:0;}
static const char *host_label(int row) {return row?"Change disc":"Pause";}
static bool host_set(int player,int row,Uint32 pad) {host_pads[player][row]=pad;return true;}
static const RrComboHost host_rows={2,host_pad,host_label,host_set};
static void bind_pad(int index,int a,int b) {     /* as the F2 page does: a start, the buttons, all let go */
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(index,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,a,1);if(b>=0)button(8,b,1);button(8,a,0);if(b>=0)button(8,b,0);
    rr_options_fired(RR_COMBO_SHOT);rr_options_fired(RR_COMBO_MAX);     /* as a frame between */
}
static void nested(void) {
    enum {SEL=SDL_CONTROLLER_BUTTON_BACK,R1=SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,L1=SDL_CONTROLLER_BUTTON_LEFTSHOULDER,
          GUIDE=SDL_CONTROLLER_BUTTON_GUIDE,START=SDL_CONTROLLER_BUTTON_START,R3=SDL_CONTROLLER_BUTTON_RIGHTSTICK};
    rr_options_init(L"Fixture");rr_remove(rr_options.file);rr_options_init(L"Fixture");
    now_ms=100000;
    /* Screenshot on Select, Quick save on Select + R1, Quick load on Select + R1 + L1: all taken, none refused. */
    bind_pad(RR_COMBO_SHOT,SEL,-1);bind_pad(RR_COMBO_SAVE,SEL,R1);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_LOAD,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SEL,1);button(8,R1,1);button(8,L1,1);button(8,SEL,0);button(8,R1,0);button(8,L1,0);
    assert(rr_options.combo[RR_COMBO_SHOT].pad==(1<<SEL) && rr_options.combo[RR_COMBO_SAVE].pad==((1<<SEL)|(1<<R1)) &&
           rr_options.combo[RR_COMBO_LOAD].pad==((1<<SEL)|(1<<R1)|(1<<L1)) && !rr_options.move_to);
    assert(!rr_options_screenshot(0));
    /* a tap of Select is the screenshot, at the release, once */
    button(8,SEL,1);now_ms+=3000;assert(!rr_options_screenshot(0));button(8,SEL,0);assert(rr_options_screenshot(0) && !rr_options_screenshot(0));
    /* Select + R1 saves and takes no screenshot, whichever is let go first */
    button(8,SEL,1);assert(!rr_options_screenshot(0) && !rr_options_quick_save(0));
    button(8,R1,1);assert(!rr_options_screenshot(0) && !rr_options_quick_save(0));
    now_ms+=500;assert(rr_options_quick_save(0) && !rr_options_screenshot(0));
    button(8,R1,0);assert(!rr_options_quick_save(0) && !rr_options_screenshot(0));
    button(8,SEL,0);assert(!rr_options_quick_save(0) && !rr_options_screenshot(0));
    /* the three buttons: only the load, and the save is not told « hold longer » when it gives way, nor begun when L1 is let go */
    button(8,SEL,1);button(8,R1,1);assert(!rr_options_quick_save(0));now_ms+=200;assert(!rr_options_quick_save(0));
    button(8,L1,1);assert(!rr_options_quick_save(0) && !rr_options_quick_load(0));
    now_ms+=400;assert(!rr_options_quick_save(0) && !rr_options_quick_load(0));
    now_ms+=100;assert(!rr_options_quick_save(0) && rr_options_quick_load(0));
    button(8,L1,0);now_ms+=2000;assert(!rr_options_quick_save(0) && !rr_options_quick_load(0) && !rr_options_screenshot(0) && !rr_options.let_go);
    button(8,R1,0);button(8,SEL,0);assert(!rr_options_quick_save(0) && !rr_options_quick_load(0) && !rr_options_screenshot(0) && !rr_options.let_go);
    /* a window that loses the focus while a press waits takes no screenshot */
    button(8,SEL,1);assert(!rr_options_screenshot(0));
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_WINDOWEVENT;e.window.event=SDL_WINDOWEVENT_FOCUS_LOST;rr_options_event(&e,&menu,false);
    assert(!rr_options_screenshot(0));
    e.window.event=SDL_WINDOWEVENT_FOCUS_GAINED;rr_options_event(&e,&menu,false);assert(!rr_options_screenshot(0));
    /* a pad unplugged while a press waits: the same */
    button(8,SEL,1);assert(!rr_options_screenshot(0));
    memset(&e,0,sizeof e);e.type=SDL_CONTROLLERDEVICEREMOVED;e.cdevice.which=8;rr_options_event(&e,&menu,false);assert(!rr_options_screenshot(0));
    /* Fast forward on R2 starts at once and stops for Max speed on R2 + L2, which is a press at once; R2 alone afterwards starts nothing */
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_MAX,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,32767);
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);
    assert(rr_options.combo[RR_COMBO_MAX].pad==(int)(RR_PAD_L2|RR_PAD_R2) && !rr_options_max_speed(0) && !rr_options_fast_forward(0));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);assert(rr_options_fast_forward(0) && !rr_options_max_speed(0));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,32767);assert(!rr_options_fast_forward(0) && rr_options_max_speed(0) && !rr_options_max_speed(0));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);assert(!rr_options_fast_forward(0) && !rr_options_max_speed(0));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);assert(!rr_options_fast_forward(0));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);assert(rr_options_fast_forward(0));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);assert(!rr_options_fast_forward(0));
    /* Options (Guide) alone opens at the press; once Autofire is on Guide + R1, at the release, and not after Guide + R1 */
    button(8,GUIDE,1);assert(rr_options.menu_request);rr_options.menu_request=0;button(8,GUIDE,0);
    rr_options_fired(RR_COMBO_FIRE);bind_pad(RR_COMBO_FIRE,GUIDE,R1);
    assert(rr_options.combo[RR_COMBO_FIRE].pad==((1<<GUIDE)|(1<<R1)) && !rr_options_autofire(0));
    assert(!strcmp(rr_combo_label(RR_COMBO_FIRE),"Autofire"));
    button(8,GUIDE,1);assert(!rr_options.menu_request);button(8,GUIDE,0);assert(rr_options.menu_request && rr_options.menu_hold);
    rr_options.menu_request=0;rr_options_autofire(0);
    /* the release seen by an event that is not its own (the machine took the button's): Options acts, the event stays the host's */
    button(8,GUIDE,1);assert(!rr_options.menu_request);
    memset(&e,0,sizeof e);e.type=SDL_CONTROLLERBUTTONUP;e.cbutton.which=8;e.cbutton.button=GUIDE;rr_options_observe(&e);
    memset(&e,0,sizeof e);e.type=SDL_CONTROLLERDEVICEADDED;assert(!rr_options_event(&e,&menu,false) && rr_options.menu_request);
    rr_options.menu_request=0;rr_options_autofire(0);
    button(8,GUIDE,1);button(8,R1,1);assert(rr_options_autofire(0) && !rr_options_autofire(0));
    button(8,R1,0);button(8,GUIDE,0);assert(!rr_options.menu_request && !rr_options_autofire(0));
    button(8,R1,1);button(8,GUIDE,1);assert(rr_options_autofire(0) && !rr_options.menu_request);button(8,R1,0);button(8,GUIDE,0);
    assert(!rr_options.menu_request && !rr_options_autofire(0));
    /* R3 + Select is the chat's: no press takes it; in a session it contains Select, whose screenshot then waits and gives way. */
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_FIRE,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,R3,1);button(8,SEL,1);button(8,R3,0);button(8,SEL,0);
    assert(rr_options.combo[RR_COMBO_FIRE].pad==((1<<GUIDE)|(1<<R1)) && strstr(rr_options.status,"R3 + Select"));
    rr_options_screenshot(0);rr_options.suppressed=0;rr_combo_clear(RR_COMBO_SAVE,true);rr_combo_clear(RR_COMBO_LOAD,true);rr_combo_clear(RR_COMBO_RESTART,true);
    button(8,SEL,1);assert(rr_options_screenshot(0));button(8,SEL,0);assert(!rr_options_screenshot(0));
    rr_options.chat=true;
    button(8,SEL,1);assert(!rr_options_screenshot(0));button(8,R3,1);assert(!rr_options_screenshot(0));
    button(8,R3,0);button(8,SEL,0);assert(!rr_options_screenshot(0));rr_options.chat=false;
    /* The host's own actions: equal to a row of the table, both ways, and to one another; player 2's know nothing of the table. */
    rr_options.host=&host_rows;host_pads[0][0]=1u<<START;
    assert(rr_pad_longer(0,1u<<START,0,false)==false && rr_pad_longer(0,1u<<R1,0,false) && !rr_pad_longer(1,1u<<R1,0,false));
    bind_pad(RR_COMBO_FIRE,START,-1);
    assert(rr_options.move_to==RR_COMBO_FIRE+1 && !strcmp(rr_options.status,"Pause uses it: move it here?"));
    button(8,SDL_CONTROLLER_BUTTON_A,1);button(8,SDL_CONTROLLER_BUTTON_A,0);
    assert(!rr_options.move_to && !host_pads[0][0] && rr_options.combo[RR_COMBO_FIRE].pad==(1<<START));
    bind_pad(RR_COMBO_HOST+1,SEL,-1);assert(!strcmp(rr_options.status,"Screenshot uses it: move it here?"));
    button(8,SDL_CONTROLLER_BUTTON_A,1);button(8,SDL_CONTROLLER_BUTTON_A,0);
    assert(host_pads[0][1]==1u<<SEL && !rr_options.combo[RR_COMBO_SHOT].pad && !strcmp(rr_combo_hint(RR_COMBO_HOST+1,true),""));
    char value[80];rr_options.host_player=1;
    bind_pad(RR_COMBO_HOST,SEL,R1);assert(host_pads[1][0]==((1u<<SEL)|(1u<<R1)) && !rr_options.move_to);
    rr_combo_value(value,sizeof value,RR_COMBO_HOST,true);assert(!strcmp(value,"Select + R1"));
    bind_pad(RR_COMBO_HOST,START,-1);assert(!rr_options.move_to && host_pads[1][0]==1u<<START);
    rr_options.host_player=0;rr_options.host=NULL;
    rr_remove(rr_options.file);
}
/* Arthur, 15 December 2026: the look (F3) and the display mode (F4) on the pad. Unassigned at first, F3 and F4 fixed on the keyboard; once
 * bound, the look acts at the press (he walks several in a row), once per press; the display mode after a quarter of a second, once per
 * hold; let go sooner, nothing. */
/* The third review of 15 December 2026: one press that completes several keyboard combinations is the longest one's; a press is for its own
 * frame, never kept; Ctrl + F1 to F12 stay the kit's on a computer that has the keyboard; a Ctrl, Alt or Shift of the game is refused. */
static bool third_keyboard(int index,const SDL_Scancode *keys,int count) {      /* as F2's keyboard page: a start, the keys, all let go */
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(index,false);key(SDL_SCANCODE_RETURN,0);
    for(int i=0;i<count;++i)key(keys[i],1);
    for(int i=count-1;i>=0;--i)key(keys[i],0);
    rr_options_quit(0);rr_options_restart(0);                                    /* a frame between */
    return rr_options.combo[index].key[0]!=0;
}
static bool third_taken(const int keys[3]) {for(int i=0;i<3;++i)if(keys[i]==SDL_SCANCODE_RCTRL)return true;return false;}
static bool pressed_used(int code) {                                             /* what the host is told of this press */
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_KEYDOWN;e.key.keysym.scancode=(SDL_Scancode)code;return rr_options_event(&e,&menu,false);
}
static void third(void) {
    static const SDL_Scancode ctrl_q[]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_Q},ctrl_shift_q[]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_LSHIFT,SDL_SCANCODE_Q},
        ctrl_f12[]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_F12},ctrl_f8[]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_F8},right[]={SDL_SCANCODE_RCTRL,SDL_SCANCODE_Q};
    rr_options_init(L"Fixture");rr_remove(rr_options.file);rr_options_init(L"Fixture");
    now_ms=500000;menu=0;
    /* 2. Quit on Ctrl + Shift + Q, Restart on Ctrl + Q: the longer asks, and no restart waits behind it; the shorter alone restarts */
    assert(third_keyboard(RR_COMBO_QUIT,ctrl_shift_q,3) && third_keyboard(RR_COMBO_RESTART,ctrl_q,2));
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_LSHIFT,1);key(SDL_SCANCODE_Q,1);assert(rr_options_quit(0));
    for(int i=0;i<4;++i){now_ms+=16;assert(!rr_options_restart(0) && !rr_options_quit(0));}
    key(SDL_SCANCODE_Q,0);key(SDL_SCANCODE_LSHIFT,0);key(SDL_SCANCODE_Q,1);assert(!rr_options_quit(0) && rr_options_restart(0) && !rr_options_restart(0));
    key(SDL_SCANCODE_Q,0);key(SDL_SCANCODE_LCTRL,0);
    /* the other way round: Restart the longer one */
    rr_combo_clear(0,false);rr_combo_clear(1,false);
    assert(third_keyboard(RR_COMBO_RESTART,ctrl_shift_q,3) && third_keyboard(RR_COMBO_QUIT,ctrl_q,2));
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_LSHIFT,1);key(SDL_SCANCODE_Q,1);assert(!rr_options_quit(0) && rr_options_restart(0));
    key(SDL_SCANCODE_Q,0);key(SDL_SCANCODE_LSHIFT,0);key(SDL_SCANCODE_LCTRL,0);assert(!rr_options_quit(0) && !rr_options_restart(0));
    /* 3. a pad button held since a menu or a capture (suppressed): Quit asks at once, and nothing is left for the release */
    button(8,SDL_CONTROLLER_BUTTON_Y,1);rr_options.suppressed=1;
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_Q,1);assert(rr_options_quit(0) && !rr_options_quit(0));
    key(SDL_SCANCODE_Q,0);key(SDL_SCANCODE_LCTRL,0);button(8,SDL_CONTROLLER_BUTTON_Y,0);
    for(int i=0;i<4;++i){now_ms+=500;assert(!rr_options_quit(0) && !rr_options_restart(0));}
    /* the press and the window lost in one batch, then the window back: the press is gone */
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_Q,1);
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_WINDOWEVENT;e.window.event=SDL_WINDOWEVENT_FOCUS_LOST;rr_options_event(&e,&menu,false);
    e.window.event=SDL_WINDOWEVENT_FOCUS_GAINED;rr_options_event(&e,&menu,false);
    assert(!rr_options_quit(0));now_ms+=1000;assert(!rr_options_quit(0));key(SDL_SCANCODE_Q,0);key(SDL_SCANCODE_LCTRL,0);
    /* 4. the computer has the keyboard: Ctrl + F12 asks, Ctrl + Q does not; with Alt (AltGr is Ctrl + Alt) not either */
    assert(third_keyboard(RR_COMBO_RESTART,ctrl_f12,2));rr_options.keyboard_guest=true;
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_F12,1);assert(rr_options_restart(0));key(SDL_SCANCODE_F12,0);
    key(SDL_SCANCODE_RALT,1);key(SDL_SCANCODE_F12,1);assert(!rr_options_restart(0));key(SDL_SCANCODE_F12,0);key(SDL_SCANCODE_RALT,0);
    key(SDL_SCANCODE_Q,1);assert(!rr_options_quit(0));key(SDL_SCANCODE_Q,0);key(SDL_SCANCODE_LCTRL,0);rr_options.keyboard_guest=false;
    /* the key that completes it is the combination's, the key alone the host's (F8 saves, Ctrl + F12 is the fallback hints') */
    assert(third_keyboard(RR_COMBO_QUIT,ctrl_f8,2));
    assert(!pressed_used(SDL_SCANCODE_F8));key(SDL_SCANCODE_F8,0);assert(!rr_options_quit(0));
    key(SDL_SCANCODE_LCTRL,1);assert(pressed_used(SDL_SCANCODE_F8));assert(rr_options_quit(0));key(SDL_SCANCODE_F8,0);key(SDL_SCANCODE_LCTRL,0);
    /* a Ctrl of the game (the Spectrum's Fire is Right Ctrl): refused, the row stays as it was; the other Ctrl is taken */
    static const RrComboHost host={0,NULL,NULL,NULL,third_taken};
    rr_options.host=&host;rr_combo_clear(0,false);
    assert(!third_keyboard(RR_COMBO_QUIT,right,2) && !strcmp(rr_options.status,"Reserved key or config unavailable"));
    assert(third_keyboard(RR_COMBO_QUIT,ctrl_q,2));
    rr_options.host=NULL;rr_combo_clear(0,false);rr_combo_clear(1,false);
}
/* D68: Ctrl+F4 and Ctrl+Shift+F4 are « Frame on this screen »: no Quit, Restart or Screenshot on them; Ctrl+Alt+F4 stays refused (the
 * window's close), Ctrl+F5 is taken. */
static void frame_keys(void) {
    static const SDL_Scancode ctrl_f4[]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_F4},ctrl_shift_f4[]={SDL_SCANCODE_RCTRL,SDL_SCANCODE_LSHIFT,SDL_SCANCODE_F4},
        ctrl_f5[]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_F5};
    rr_options_init(L"Fixture");rr_remove(rr_options.file);rr_options_init(L"Fixture");
    now_ms=700000;menu=0;
    static const int rows[]={RR_COMBO_QUIT,RR_COMBO_RESTART,RR_COMBO_SHOT};
    for(int i=0;i<3;++i) {
        rr_combo_clear(rows[i],false);
        assert(!third_keyboard(rows[i],ctrl_f4,2) && !rr_options.combo[rows[i]].key[0]);
        assert(!third_keyboard(rows[i],ctrl_shift_f4,3) && !rr_options.combo[rows[i]].key[0]);
        assert(third_keyboard(rows[i],ctrl_f5,2));
        rr_combo_clear(rows[i],false);
    }
}
/* The review of 15 December 2026. 1: a keyboard Quit or Restart never acts while a menu is open, nor when the menu closes with its key still
 * down; alone, a key the menus use is refused. 2: a key still down when the window comes back acts only once it was let go. 3: a held row
 * inside a longer one acts at its release (held its time) or after the longer row's hold, never before the longer one is complete. */
static void review(void) {
    enum {SEL=SDL_CONTROLLER_BUTTON_BACK,LB=SDL_CONTROLLER_BUTTON_LEFTSHOULDER,RB=SDL_CONTROLLER_BUTTON_RIGHTSHOULDER};
    rr_options_init(L"Fixture");rr_remove(rr_options.file);rr_options_init(L"Fixture");
    now_ms=300000;
    /* The second review (the same day): keyboard Quit and Restart act at the KEYDOWN that completes them, not a repeat, never polled; they
     * hold Ctrl or Alt and a key; never in a menu, nor while the computer has the keyboard, nor in the 300 ms after the window comes back. */
    static const SDL_Scancode refused[]={SDL_SCANCODE_RETURN,SDL_SCANCODE_HOME,SDL_SCANCODE_F5,SDL_SCANCODE_SPACE,SDL_SCANCODE_U};
    for(int row=0;row<2;++row) {
        for(size_t i=0;i<sizeof refused/sizeof refused[0];++i) {           /* a plain key */
            key(SDL_SCANCODE_RETURN,1);rr_combo_start(row,false);key(SDL_SCANCODE_RETURN,0);
            key(refused[i],1);key(refused[i],0);
            assert(!rr_options.capture && !rr_options.combo[row].key[0] && !strcmp(rr_options.status,"Ctrl or Alt with a key"));
        }
        static const SDL_Scancode pairs[][2]={{SDL_SCANCODE_LSHIFT,SDL_SCANCODE_U},{SDL_SCANCODE_LCTRL,SDL_SCANCODE_LALT},
                                              {SDL_SCANCODE_LALT,SDL_SCANCODE_RETURN},{SDL_SCANCODE_LALT,SDL_SCANCODE_F4}};
        for(size_t i=0;i<sizeof pairs/sizeof pairs[0];++i) {               /* Shift + a key, modifiers alone, the window's own chords */
            key(SDL_SCANCODE_RETURN,1);rr_combo_start(row,false);key(SDL_SCANCODE_RETURN,0);
            key(pairs[i][0],1);key(pairs[i][1],1);key(pairs[i][1],0);key(pairs[i][0],0);
            assert(!rr_options.capture && !rr_options.combo[row].key[0] && !strcmp(rr_options.status,"Ctrl or Alt with a key"));
        }
    }
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(0,false);key(SDL_SCANCODE_RETURN,0);
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);key(SDL_SCANCODE_LCTRL,0);
    assert(rr_options.combo[0].key[0]==SDL_SCANCODE_LCTRL && rr_options.combo[0].key[1]==SDL_SCANCODE_RETURN);
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(1,false);key(SDL_SCANCODE_RETURN,0);
    key(SDL_SCANCODE_RALT,1);key(SDL_SCANCODE_U,1);key(SDL_SCANCODE_U,0);key(SDL_SCANCODE_RALT,0);
    assert(rr_options.combo[1].key[0]==SDL_SCANCODE_RALT && rr_options.combo[1].key[1]==SDL_SCANCODE_U);
    assert(!rr_options_quit(0) && !rr_options_restart(0));
    /* at the KEYDOWN that completes it, once; a key repeat does nothing; the key held does nothing more */
    menu=0;key(SDL_SCANCODE_RALT,1);assert(!rr_options_restart(0));key(SDL_SCANCODE_U,1);assert(rr_options_restart(0) && !rr_options_restart(0));
    {SDL_Event again;memset(&again,0,sizeof again);again.type=SDL_KEYDOWN;again.key.repeat=1;again.key.keysym.scancode=SDL_SCANCODE_U;
     rr_options_event(&again,&menu,false);assert(!rr_options_restart(0));}
    key(SDL_SCANCODE_U,0);key(SDL_SCANCODE_RALT,0);assert(!rr_options_restart(0));
    /* never in a menu, tested on the event itself: Quit on Ctrl + Enter, « Quit? » opened, Enter answers No and closes it: not asked again */
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_RETURN,1);assert(rr_options_quit(0));                  /* « Quit? » opens */
    key(SDL_SCANCODE_RETURN,0);menu=RR_OPTIONS_MENU;key(SDL_SCANCODE_RETURN,1);menu=0;                 /* Enter, in the menu, closes it */
    assert(!rr_options_quit(0));key(SDL_SCANCODE_RETURN,0);key(SDL_SCANCODE_LCTRL,0);assert(!rr_options_quit(0));
    menu=RR_OPTIONS_MENU;key(SDL_SCANCODE_RALT,1);key(SDL_SCANCODE_U,1);menu=0;assert(!rr_options_restart(0));key(SDL_SCANCODE_U,0);key(SDL_SCANCODE_RALT,0);
    /* never while the computer has the keyboard (the host says it, as for Screenshot) */
    rr_options.keyboard_guest=true;key(SDL_SCANCODE_RALT,1);key(SDL_SCANCODE_U,1);assert(!rr_options_restart(0));key(SDL_SCANCODE_U,0);key(SDL_SCANCODE_RALT,0);
    rr_options.keyboard_guest=false;
    /* the window comes back: nothing for 300 ms, a key held across included; then as ever */
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_WINDOWEVENT;e.window.event=SDL_WINDOWEVENT_FOCUS_LOST;rr_options_event(&e,&menu,false);
    e.window.event=SDL_WINDOWEVENT_FOCUS_GAINED;rr_options_event(&e,&menu,false);
    key(SDL_SCANCODE_RALT,1);key(SDL_SCANCODE_U,1);assert(!rr_options_restart(0));now_ms+=299;
    {SDL_Event again;memset(&again,0,sizeof again);again.type=SDL_KEYDOWN;again.key.keysym.scancode=SDL_SCANCODE_U;
     rr_options_event(&again,&menu,false);assert(!rr_options_restart(0));}                              /* SDL forgot it: a new KEYDOWN */
    key(SDL_SCANCODE_U,0);key(SDL_SCANCODE_RALT,0);now_ms+=1;
    key(SDL_SCANCODE_RALT,1);key(SDL_SCANCODE_U,1);assert(rr_options_restart(0));key(SDL_SCANCODE_U,0);key(SDL_SCANCODE_RALT,0);
    /* a 1.15.0 file: Quit on Space, Restart on Enter (legal then, held 0.5 s): put aside, written unassigned, said once at the first event */
    rr_options_store(L"quit_key0",SDL_SCANCODE_SPACE);rr_options_store(L"quit_key1",0);rr_options_store(L"quit_key2",0);
    rr_options_store(L"restart_key0",SDL_SCANCODE_RETURN);rr_options_store(L"restart_key1",0);rr_options_store(L"restart_key2",0);
    rr_options_init(L"Fixture");
    assert(!rr_options.combo[0].key[0] && !rr_options.combo[1].key[0] && rr_options.old_keys);
    assert(rr_ini_int(L"Fixture.Options",L"quit_key0",-1,rr_options.file)==0 && rr_ini_int(L"Fixture.Options",L"restart_key0",-1,rr_options.file)==0);
    key(SDL_SCANCODE_SPACE,1);assert(!rr_options_quit(0) && rr_options.notice && !strcmp(rr_options.status,"Keyboard Quit and Restart need Ctrl or Alt: unassigned"));
    key(SDL_SCANCODE_SPACE,0);rr_options.notice=0;
    rr_options_init(L"Fixture");assert(!rr_options.old_keys);
    key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);assert(!rr_options.notice && !rr_options_restart(0));
    /* a 1.15.0 entry that keeps the rule (Ctrl + Q) stays */
    rr_options_store(L"quit_key0",SDL_SCANCODE_LCTRL);rr_options_store(L"quit_key1",SDL_SCANCODE_Q);rr_options_init(L"Fixture");
    assert(rr_options.combo[0].key[0]==SDL_SCANCODE_LCTRL && rr_options.combo[0].key[1]==SDL_SCANCODE_Q && !rr_options.old_keys);
    rr_combo_clear(0,false);
    /* 3. Quick save Select + LB (0.25 s) inside Quick load Select + LB + RB (0.5 s) */
    bind_pad(RR_COMBO_SAVE,SEL,LB);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_LOAD,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SEL,1);button(8,LB,1);button(8,RB,1);button(8,SEL,0);button(8,LB,0);button(8,RB,0);
    assert(rr_options.combo[RR_COMBO_LOAD].pad==((1<<SEL)|(1<<LB)|(1<<RB)) && !rr_options.move_to);
    assert(!rr_options_quick_save(0) && !rr_options_quick_load(0));
    /* RB 300 ms after Select + LB: the load alone, after its own hold; no save before it */
    button(8,SEL,1);button(8,LB,1);assert(!rr_options_quick_save(0));now_ms+=300;assert(!rr_options_quick_save(0) && !rr_options_quick_load(0));
    button(8,RB,1);assert(!rr_options_quick_save(0) && !rr_options_quick_load(0));now_ms+=499;assert(!rr_options_quick_load(0));
    now_ms+=1;assert(rr_options_quick_load(0) && !rr_options_quick_save(0));
    button(8,RB,0);button(8,LB,0);button(8,SEL,0);assert(!rr_options_quick_save(0) && !rr_options_quick_load(0) && !rr_options.let_go);
    /* Select + LB alone, held 0.3 s then let go: the save, at the release */
    button(8,SEL,1);button(8,LB,1);assert(!rr_options_quick_save(0));now_ms+=300;assert(!rr_options_quick_save(0));
    button(8,LB,0);assert(rr_options_quick_save(0) && !rr_options_quick_save(0));button(8,SEL,0);
    /* held past the longer row's hold, without RB: the save while still held, once */
    button(8,SEL,1);button(8,LB,1);assert(!rr_options_quick_save(0));now_ms+=499;assert(!rr_options_quick_save(0));
    now_ms+=1;assert(rr_options_quick_save(0));now_ms+=1000;assert(!rr_options_quick_save(0));button(8,LB,0);button(8,SEL,0);assert(!rr_options_quick_save(0));
    /* let go too soon: nothing, and once « hold longer » */
    rr_options.let_go=0;button(8,SEL,1);button(8,LB,1);assert(!rr_options_quick_save(0));now_ms+=150;button(8,LB,0);
    assert(!rr_options_quick_save(0) && rr_options.let_go==RR_COMBO_SAVE+1);button(8,SEL,0);rr_options.let_go=0;
    rr_combo_clear(RR_COMBO_SAVE,true);rr_combo_clear(RR_COMBO_LOAD,true);rr_combo_clear(0,false);rr_combo_clear(1,false);
}
static void views(void) {
    enum {SEL=SDL_CONTROLLER_BUTTON_BACK,X=SDL_CONTROLLER_BUTTON_X,Y=SDL_CONTROLLER_BUTTON_Y};
    rr_options_init(L"Fixture");rr_remove(rr_options.file);rr_options_init(L"Fixture");
    char value[80];
    assert(!rr_options.combo[RR_COMBO_LOOK].pad && !rr_options.combo[RR_COMBO_MODE].pad);
    assert(!rr_combo_set(RR_COMBO_LOOK,true) && rr_combo_set(RR_COMBO_LOOK,false) && !rr_combo_fixed(RR_COMBO_MODE,false));
    rr_combo_value(value,sizeof value,RR_COMBO_LOOK,false);assert(!strcmp(value,rr_keyboard_name(SDL_SCANCODE_F3)));
    rr_combo_value(value,sizeof value,RR_COMBO_MODE,false);assert(!strcmp(value,rr_keyboard_name(SDL_SCANCODE_F4)));
    rr_combo_value(value,sizeof value,RR_COMBO_MODE,true);assert(!strcmp(value,"Unassigned"));
    assert(!strcmp(rr_combo_label(RR_COMBO_LOOK),"Picture") && !strcmp(rr_combo_label(RR_COMBO_MODE),"Display"));
    now_ms=200000;
    bind_pad(RR_COMBO_LOOK,SEL,X);bind_pad(RR_COMBO_MODE,SEL,Y);
    assert(rr_options.combo[RR_COMBO_LOOK].pad==((1<<SEL)|(1<<X)) && rr_options.combo[RR_COMBO_MODE].pad==((1<<SEL)|(1<<Y)));
    assert(rr_ini_int(L"Fixture.Options",L"look_pad",-1,rr_options.file)==((1<<SEL)|(1<<X)) &&
           rr_ini_int(L"Fixture.Options",L"display_pad",-1,rr_options.file)==((1<<SEL)|(1<<Y)));
    assert(!rr_options_look(0) && !rr_options_display(0));
    button(8,SEL,1);assert(!rr_options_look(0));button(8,X,1);assert(rr_options_look(0) && !rr_options_display(0));   /* at the press */
    now_ms+=2000;assert(!rr_options_look(0));                            /* once per press */
    button(8,X,0);assert(!rr_options_look(0));button(8,X,1);assert(rr_options_look(0));button(8,X,0);assert(!rr_options_look(0));   /* again at once */
    button(8,Y,1);assert(!rr_options_display(0));now_ms+=100;button(8,Y,0);assert(!rr_options_display(0));   /* let go sooner: nothing */
    button(8,Y,1);assert(!rr_options_display(0));now_ms+=250;assert(rr_options_display(0) && !rr_options_look(0));
    button(8,Y,0);button(8,SEL,0);assert(!rr_options_look(0) && !rr_options_display(0));
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_LOOK].pad==((1<<SEL)|(1<<X)));
    /* the look on X alone, inside the display mode's Select + X: X acts when it is let go (D44's rule of a press); Select + X held is the
     * display mode's alone */
    bind_pad(RR_COMBO_LOOK,X,-1);bind_pad(RR_COMBO_MODE,SEL,X);
    assert(rr_options.combo[RR_COMBO_LOOK].pad==(1<<X) && rr_options.combo[RR_COMBO_MODE].pad==((1<<SEL)|(1<<X)) && !rr_options.move_to);
    assert(!rr_options_look(0) && !rr_options_display(0));
    button(8,X,1);assert(!rr_options_look(0));now_ms+=100;assert(!rr_options_look(0));button(8,X,0);assert(rr_options_look(0) && !rr_options_look(0));
    button(8,SEL,1);button(8,X,1);assert(!rr_options_look(0) && !rr_options_display(0));now_ms+=250;assert(rr_options_display(0) && !rr_options_look(0));
    button(8,X,0);assert(!rr_options_look(0) && !rr_options_display(0));button(8,SEL,0);assert(!rr_options_look(0) && !rr_options_display(0));
    rr_combo_clear(RR_COMBO_LOOK,true);rr_combo_clear(RR_COMBO_MODE,true);
    rr_options_init(L"Fixture");assert(!rr_options.combo[RR_COMBO_LOOK].pad && !rr_options.combo[RR_COMBO_MODE].pad);
    /* D68: Frame, the third view row: unassigned, Ctrl+F4 on the keyboard page (fixed), held a quarter of a second on the pad */
    assert(!rr_options.combo[RR_COMBO_FRAME].pad && !rr_combo_fixed(RR_COMBO_FRAME,false) && !strcmp(rr_combo_label(RR_COMBO_FRAME),"Frame"));
    /* its keys are the machine's (the host gives them: Ctrl+F4 here) */
    {const int frame[3]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_F4,0};rr_options_key_default(RR_COMBO_FRAME,frame);}
    rr_combo_value(value,sizeof value,RR_COMBO_FRAME,false);
    {char want[64];snprintf(want,sizeof want,"%s + %s",rr_keyboard_name(SDL_SCANCODE_LCTRL),rr_keyboard_name(SDL_SCANCODE_F4));assert(!strcmp(value,want));}
    assert(!strcmp(rr_combo_info[RR_COMBO_FRAME].hint,"Hold 0.25 s: frame the picture") && rr_combo_info[RR_COMBO_FRAME].hold_ms==250);
    bind_pad(RR_COMBO_FRAME,SEL,Y);assert(rr_ini_int(L"Fixture.Options",L"frame_pad",-1,rr_options.file)==((1<<SEL)|(1<<Y)));
    button(8,SEL,1);button(8,Y,1);assert(!rr_options_frame(0));now_ms+=249;assert(!rr_options_frame(0));
    now_ms+=1;assert(rr_options_frame(0) && !rr_options_display(0));now_ms+=1000;assert(!rr_options_frame(0));
    button(8,Y,0);button(8,SEL,0);assert(!rr_options_frame(0));
    rr_combo_clear(RR_COMBO_FRAME,true);rr_options_init(L"Fixture");assert(!rr_options.combo[RR_COMBO_FRAME].pad);
    /* 16 December 2026: Previous look, after Frame in the table: unassigned on the pad, Shift+F3 on the keyboard (fixed), a press */
    assert(RR_COMBO_BACK==RR_COMBO_FRAME+1 && RR_COMBO_SWAP==RR_COMBO_BACK+1 && RR_COMBO_ROWS==RR_COMBO_SWAP+1 && !rr_options.combo[RR_COMBO_BACK].pad);
    assert(!rr_combo_fixed(RR_COMBO_BACK,false) && !strcmp(rr_combo_label(RR_COMBO_BACK),"Previous look") && !rr_combo_info[RR_COMBO_BACK].hold_ms);
    rr_combo_value(value,sizeof value,RR_COMBO_BACK,false);
    {char want[64];snprintf(want,sizeof want,"%s + %s",rr_keyboard_name(SDL_SCANCODE_LSHIFT),rr_keyboard_name(SDL_SCANCODE_F3));assert(!strcmp(value,want));}
    bind_pad(RR_COMBO_BACK,SEL,X);assert(rr_ini_int(L"Fixture.Options",L"look_back_pad",-1,rr_options.file)==((1<<SEL)|(1<<X)));
    button(8,SEL,1);button(8,X,1);assert(rr_options_look_back(0) && !rr_options_look(0));now_ms+=1000;assert(!rr_options_look_back(0));
    button(8,X,0);button(8,SEL,0);assert(!rr_options_look_back(0));
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_BACK].pad==((1<<SEL)|(1<<X)));
    rr_combo_clear(RR_COMBO_BACK,true);rr_options_init(L"Fixture");assert(!rr_options.combo[RR_COMBO_BACK].pad);
    /* 30 December 2026: the machine's own swap, the last row: nothing at all until a host names it; then Ctrl+Alt+J, no pad button, a press */
    assert(!rr_options.combo[RR_COMBO_SWAP].pad && !rr_options.combo[RR_COMBO_SWAP].key[0] && !*rr_combo_label(RR_COMBO_SWAP) && !rr_combo_info[RR_COMBO_SWAP].hold_ms);
    const int chord[3]={SDL_SCANCODE_LCTRL,SDL_SCANCODE_LALT,SDL_SCANCODE_J};
    rr_options.swap_label="Joystick or mouse";rr_options.swap_hint="Press: test";rr_options_key_default(RR_COMBO_SWAP,chord);
    assert(!strcmp(rr_combo_label(RR_COMBO_SWAP),"Joystick or mouse") && !strcmp(rr_combo_hint(RR_COMBO_SWAP,true),"Press: test") && rr_same_keys(rr_options.combo[RR_COMBO_SWAP].key,chord));
    bind_pad(RR_COMBO_SWAP,SEL,X);assert(rr_ini_int(L"Fixture.Options",L"swap_pad",-1,rr_options.file)==((1<<SEL)|(1<<X)));
    button(8,SEL,1);button(8,X,1);assert(rr_options_swap(0));now_ms+=1000;assert(!rr_options_swap(0));button(8,X,0);button(8,SEL,0);assert(!rr_options_swap(0));
    /* its buttons asked for by another row: said by the machine's name of it, moved on a yes */
    bind_pad(RR_COMBO_LOOK,SEL,X);assert(rr_options.move_to==RR_COMBO_LOOK+1 && !strcmp(rr_options.status,"Joystick or mouse uses it: move it here?"));
    key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);assert(!rr_options.combo[RR_COMBO_SWAP].pad && rr_options.combo[RR_COMBO_LOOK].pad==((1<<SEL)|(1<<X)));
    rr_combo_clear(RR_COMBO_LOOK,true);
    /* a computer's fixed keys leave it to the player, with Ctrl or Alt, and never on the machine's own chords */
    rr_options.keys_fixed=true;assert(rr_combo_fixed(RR_COMBO_LOOK,false) && !rr_combo_fixed(RR_COMBO_SWAP,false));
    rr_combo_start(RR_COMBO_SWAP,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_K,1);key(SDL_SCANCODE_K,0);
    assert(!strcmp(rr_options.status,"Ctrl or Alt with a key") && rr_same_keys(rr_options.combo[RR_COMBO_SWAP].key,chord));
    rr_combo_start(RR_COMBO_SWAP,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_L,1);key(SDL_SCANCODE_L,0);key(SDL_SCANCODE_LCTRL,0);
    assert(rr_options.combo[RR_COMBO_SWAP].key[0]==SDL_SCANCODE_LCTRL && rr_options.combo[RR_COMBO_SWAP].key[1]==SDL_SCANCODE_L && !rr_options.combo[RR_COMBO_SWAP].key[2]);
    rr_combo_clear(RR_COMBO_SWAP,false);rr_options.keys_fixed=false;
    rr_options_read_keys();assert(!rr_options.combo[RR_COMBO_SWAP].key[0]);      /* cleared is kept */
    rr_combo_default(RR_COMBO_SWAP,false);assert(rr_same_keys(rr_options.combo[RR_COMBO_SWAP].key,chord));
    for (int i=0;i<3;++i) rr_ini_erase(L"Fixture.Options",i==0?L"swap_key0":i==1?L"swap_key1":L"swap_key2",rr_options.file);
    rr_ini_erase(L"Fixture.Options",L"swap_pad",rr_options.file);
    /* a file of before that has these keys on Quit: Quit keeps them, the new row has none */
    rr_ini_set(L"Fixture.Options",L"quit_key0",L"224",rr_options.file);rr_ini_set(L"Fixture.Options",L"quit_key1",L"226",rr_options.file);rr_ini_set(L"Fixture.Options",L"quit_key2",L"13",rr_options.file);
    rr_options_init(L"Fixture");rr_options_key_default(RR_COMBO_SWAP,chord);
    assert(rr_same_keys(rr_options.combo[RR_COMBO_QUIT].key,chord) && !rr_options.combo[RR_COMBO_SWAP].key[0]);
    for (int i=0;i<3;++i) rr_ini_erase(L"Fixture.Options",i==0?L"quit_key0":i==1?L"quit_key1":L"quit_key2",rr_options.file);
    rr_options_init(L"Fixture");
    /* the keyboard's Quick save and Quick load stay F8 and F9 (fixed, the host's keys): no hold there either */
    assert(rr_combo_hold_ms(RR_COMBO_SAVE,1)==0 && rr_combo_hold_ms(RR_COMBO_SAVE,2)==250 && rr_combo_hold_ms(RR_COMBO_QUIT,1)==0);
}
static void chords(void) {
    rr_options_init(L"Fixture");rr_mkdir(rr_options.dir);rr_remove(rr_options.file);
    rr_options_init(L"Fixture");
    assert(rr_options.combo[0].pad==(int)RR_OPTIONS_QUIT_PAD && rr_options.combo[1].pad==(int)RR_OPTIONS_RESTART_PAD &&
           !rr_options.combo[0].key[0] && !rr_options.combo[1].key[0] && !SDL_AtomicGet(&rr_options.audio_mode));
    rr_ini_set(L"Unrelated",L"keep",L"42",rr_options.file);
    key(SDL_SCANCODE_F10,1);key(SDL_SCANCODE_F10,0);assert(!menu);
    open_options();
    RrOptionRows rows=fixture_rows();
    assert(rows.count==5 && rows.keys[1]==RR_ROW_AUDIO);
    rr_options.row=1;assert(page_key(&rows,SDL_SCANCODE_RETURN)==-1 && SDL_AtomicGet(&rr_options.audio_mode)==1);
    /* Left/Right turn pages: the host receives them; - steps back. */
    SDL_Event turn;memset(&turn,0,sizeof turn);turn.type=SDL_KEYDOWN;turn.key.keysym.scancode=SDL_SCANCODE_RIGHT;
    assert(!rr_options_event(&turn,&menu,false) && !rr_option_page_event(&turn,&rows) && rr_pages_step(&turn)==1);
    turn.type=SDL_KEYUP;rr_options_event(&turn,&menu,false);
    assert(page_key(&rows,SDL_SCANCODE_MINUS)==-1 && SDL_AtomicGet(&rr_options.audio_mode)==0);
    assert(page_key(&rows,SDL_SCANCODE_EQUALS)==-1 && SDL_AtomicGet(&rr_options.audio_mode)==1);
    /* A function-key row runs its shortcut; - leaves it alone. */
    rr_options.row=0;assert(page_key(&rows,SDL_SCANCODE_RETURN)==SDL_SCANCODE_F3 && page_key(&rows,SDL_SCANCODE_MINUS)==-1);
    menu=0; /* hosts close F2 on Escape */
    /* Quit with the keyboard: player 1's keyboard page starts the capture on
     * Enter; the combination is taken once every key is released. */
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(0,false);key(SDL_SCANCODE_RETURN,0);
    assert(rr_options.capture==1 && rr_options.armed);
    key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_Q,1);
    key(SDL_SCANCODE_Q,0);assert(rr_options.capture);
    key(SDL_SCANCODE_LCTRL,0);assert(!rr_options.capture && rr_options.combo[0].key[0]==SDL_SCANCODE_LCTRL);
    assert(!rr_options_quit(menu));
    /* 15 December 2026: a keyboard combination acts at its press, no hold (Arthur: « surtout pas » a hold on the keyboard) */
    now_ms=100;key(SDL_SCANCODE_LCTRL,1);assert(!rr_options_quit(menu));key(SDL_SCANCODE_Q,1);assert(rr_options_quit(menu));
    key(SDL_SCANCODE_Q,0);assert(!rr_options_quit(menu));key(SDL_SCANCODE_LCTRL,0);
    rr_options_init(L"Fixture");
    assert(SDL_AtomicGet(&rr_options.audio_mode)==1 && rr_options.combo[0].key[1]==SDL_SCANCODE_Q);
    assert(rr_ini_int(L"Unrelated",L"keep",0,rr_options.file)==42);
    /* A binding capture must receive function keys and Guide untouched. */
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_KEYDOWN;e.key.keysym.scancode=SDL_SCANCODE_F10;
    assert(!rr_options_event(&e,&menu,true));key(SDL_SCANCODE_F10,0);
    button(8,SDL_CONTROLLER_BUTTON_GUIDE,1);button(8,SDL_CONTROLLER_BUTTON_GUIDE,0);
    assert(rr_options.menu_request);rr_options.menu_request=0;menu=RR_OPTIONS_MENU;
    /* 1.9.0: Options is a combination like the others: Guide by default; LB + A taken; R3 + Select (the chat's) and Select +
     * Start (Restart's) refused; while LB + A is held after it fired, A is hidden (menu_hold) until both are released. */
    assert(rr_options.combo[RR_COMBO_OPTIONS].pad==(int)RR_OPTIONS_MENU_PAD);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_OPTIONS,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1);button(8,SDL_CONTROLLER_BUTTON_A,1);
    button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,0);button(8,SDL_CONTROLLER_BUTTON_A,0);
    const int lb_a=(1<<SDL_CONTROLLER_BUTTON_LEFTSHOULDER)|(1<<SDL_CONTROLLER_BUTTON_A);
    assert(rr_options.combo[RR_COMBO_OPTIONS].pad==lb_a);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_OPTIONS,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_RIGHTSTICK,1);button(8,SDL_CONTROLLER_BUTTON_BACK,1);
    button(8,SDL_CONTROLLER_BUTTON_RIGHTSTICK,0);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    assert(rr_options.combo[RR_COMBO_OPTIONS].pad==lb_a && strstr(rr_options.status,"R3 + Select"));
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_OPTIONS,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_START,1);button(8,SDL_CONTROLLER_BUTTON_BACK,1);
    button(8,SDL_CONTROLLER_BUTTON_START,0);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    assert(rr_options.combo[RR_COMBO_OPTIONS].pad==lb_a && strstr(rr_options.status,"Restart"));
    rr_options.status[0]=0;rr_options.suppressed=0;
    button(8,SDL_CONTROLLER_BUTTON_GUIDE,1);button(8,SDL_CONTROLLER_BUTTON_GUIDE,0);assert(!rr_options.menu_request);
    button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1);button(8,SDL_CONTROLLER_BUTTON_A,1);
    assert(rr_options.menu_request && rr_options.menu_hold==(Uint32)lb_a);
    rr_options.menu_request=0;
    button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,0);button(8,SDL_CONTROLLER_BUTTON_A,0);
    rr_combo_clear(RR_COMBO_OPTIONS,true);assert(!rr_options.combo[RR_COMBO_OPTIONS].pad);
    rr_options.suppressed=0;
    /* Quit with a controller: the gamepad page starts the capture on A (Back+Y: Start+Back is Restart's, refused). */
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(0,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_Y,1);
    button(8,SDL_CONTROLLER_BUTTON_BACK,0);button(8,SDL_CONTROLLER_BUTTON_Y,0);
    assert(rr_options.combo[0].pad==((1<<SDL_CONTROLLER_BUTTON_Y)|(1<<SDL_CONTROLLER_BUTTON_BACK)));
    menu=0;assert(!rr_options_quit(menu));
    /* Never combine buttons on different controllers. */
    button(8,SDL_CONTROLLER_BUTTON_Y,1);button(9,SDL_CONTROLLER_BUTTON_BACK,1);
    now_ms=2000;assert(!rr_options_quit(menu));now_ms=4000;assert(!rr_options_quit(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);assert(!rr_options_quit(menu));
    now_ms=5000;assert(rr_options_quit(menu));
    memset(&e,0,sizeof e);e.type=SDL_CONTROLLERDEVICEREMOVED;e.cdevice.which=8;
    rr_options_event(&e,&menu,false);assert(!rr_options_quit(menu));
    button(9,SDL_CONTROLLER_BUTTON_BACK,0);
    /* Removing the first pad must not duplicate the second pad's tracking. */
    button(9,SDL_CONTROLLER_BUTTON_Y,1);button(9,SDL_CONTROLLER_BUTTON_BACK,1);
    assert(!rr_options_quit(menu));now_ms=6000;assert(rr_options_quit(menu));
    memset(&e,0,sizeof e);e.type=SDL_WINDOWEVENT;e.window.event=SDL_WINDOWEVENT_FOCUS_LOST;
    rr_options_event(&e,&menu,false);assert(!rr_options_quit(menu));
    rr_options_init(L"Fixture");assert(rr_options.combo[0].pad);
    /* A key with Alt (15 December 2026: Ctrl or Alt and a key) or a button alone is a quit binding too: the keys at the press, the button
     * held half a second. */
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(0,false);key(SDL_SCANCODE_RETURN,0);assert(rr_options.capture);
    key(SDL_SCANCODE_LALT,1);key(SDL_SCANCODE_O,1);key(SDL_SCANCODE_O,0);key(SDL_SCANCODE_LALT,0);
    assert(!rr_options.capture && rr_options.combo[0].key[0]==SDL_SCANCODE_LALT && rr_options.combo[0].key[1]==SDL_SCANCODE_O);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(0,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    assert(!rr_options.capture && rr_options.combo[0].pad==(1<<SDL_CONTROLLER_BUTTON_BACK));
    now_ms=7000;assert(!rr_options_quit(menu));
    key(SDL_SCANCODE_LALT,1);assert(!rr_options_quit(menu));key(SDL_SCANCODE_O,1);assert(rr_options_quit(menu));
    key(SDL_SCANCODE_O,0);key(SDL_SCANCODE_LALT,0);assert(!rr_options_quit(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);now_ms=9000;assert(!rr_options_quit(menu));
    now_ms=9499;assert(!rr_options_quit(menu));now_ms=9500;assert(rr_options_quit(menu));button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    rr_options_init(L"Fixture");
    assert(rr_options.combo[0].key[1]==SDL_SCANCODE_O && rr_options.combo[0].pad==(1<<SDL_CONTROLLER_BUTTON_BACK));
    /* Default restart: Start+Select held half a second, once per hold. */
    assert(rr_options.combo[1].pad==(int)RR_OPTIONS_RESTART_PAD);
    now_ms=20000;button(8,SDL_CONTROLLER_BUTTON_START,1);assert(!rr_options_restart(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);assert(!rr_options_restart(menu));
    now_ms=20499;assert(!rr_options_restart(menu));now_ms=20500;assert(rr_options_restart(menu));
    now_ms=23000;assert(!rr_options_restart(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,0);assert(!rr_options_restart(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);now_ms=23500;assert(!rr_options_restart(menu));
    now_ms=23999;assert(!rr_options_restart(menu));now_ms=24000;assert(rr_options_restart(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,0);button(8,SDL_CONTROLLER_BUTTON_START,0);
    /* Restart rows bind like quit rows: a single key, persisted; X clears. */
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(1,false);key(SDL_SCANCODE_RETURN,0);
    key(SDL_SCANCODE_LALT,1);key(SDL_SCANCODE_I,1);key(SDL_SCANCODE_I,0);key(SDL_SCANCODE_LALT,0);assert(rr_options.combo[1].key[0]==SDL_SCANCODE_LALT&&rr_options.combo[1].key[1]==SDL_SCANCODE_I);
    rr_combo_clear(1,true);assert(!rr_options.combo[1].pad);
    now_ms=30000;assert(!rr_options_restart(menu));key(SDL_SCANCODE_LALT,1);key(SDL_SCANCODE_I,1);assert(rr_options_restart(menu));
    now_ms=31000;assert(!rr_options_restart(menu));key(SDL_SCANCODE_I,0);assert(!rr_options_restart(menu));      /* once per press */
    key(SDL_SCANCODE_I,1);assert(rr_options_restart(menu));key(SDL_SCANCODE_I,0);key(SDL_SCANCODE_LALT,0);assert(!rr_options_restart(menu));
    assert(!strcmp(rr_combo_hint(RR_COMBO_RESTART,false),"Press: restart") && !strcmp(rr_combo_hint(RR_COMBO_RESTART,true),"Hold 0.5 s: restart") &&
           !strcmp(rr_combo_hint(RR_COMBO_QUIT,false),"Press: quit") && !strcmp(rr_combo_hint(RR_COMBO_QUIT,true),"Hold 0.5 s: quit"));
    rr_options_init(L"Fixture");assert(rr_options.combo[1].key[1]==SDL_SCANCODE_I&&!rr_options.combo[1].pad);
    /* Combination rows show the binding, Unassigned or the capture prompt;
     * Escape cancels a capture. */
    char value[80];
    char want[80];snprintf(want,sizeof want,"%s + %s",rr_keyboard_name(SDL_SCANCODE_LALT),rr_keyboard_name(SDL_SCANCODE_I));
    rr_combo_value(value,sizeof value,1,false);assert(!strcmp(value,want));
    rr_combo_value(value,sizeof value,1,true);assert(!strcmp(value,"Unassigned"));
    rr_combo_start(1,true);rr_combo_value(value,sizeof value,1,true);
    assert(rr_options.capture==4 && !strcmp(value,"Press combo, then release"));
    key(SDL_SCANCODE_ESCAPE,1);key(SDL_SCANCODE_ESCAPE,0);assert(!rr_options.capture);
    /* 1.7.5: Quick save and Quick load. Unassigned by default (a file without their entries, as every earlier one); the keyboard
     * rows show F8 and F9, which Enter does not change. */
    assert(!rr_options.combo[RR_COMBO_SAVE].pad && !rr_options.combo[RR_COMBO_LOAD].pad);
    assert(!rr_combo_set(RR_COMBO_SAVE,true) && rr_combo_set(RR_COMBO_SAVE,false));
    rr_combo_value(value,sizeof value,RR_COMBO_SAVE,false);assert(!strcmp(value,rr_keyboard_name(SDL_SCANCODE_F8)));
    rr_combo_value(value,sizeof value,RR_COMBO_LOAD,false);assert(!strcmp(value,rr_keyboard_name(SDL_SCANCODE_F9)));
    rr_combo_value(value,sizeof value,RR_COMBO_LOAD,true);assert(!strcmp(value,"Unassigned"));
    /* 16 December 2026: their keyboard keys move too (no host here: no game control, no computer rule). A reserved key is refused; another
     * row's keys ask « move it here? »; a plain key is kept, written, read again; Restore-like defaults come back where the entries are gone. */
    rr_combo_start(RR_COMBO_SAVE,false);assert(rr_options.capture==5);
    key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_F1,1);key(SDL_SCANCODE_F1,0);
    assert(!rr_options.capture && !strcmp(rr_options.status,"Reserved key or config unavailable") && rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_F8);
    rr_combo_start(RR_COMBO_SAVE,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_F9,1);key(SDL_SCANCODE_F9,0);
    assert(rr_options.move_to==RR_COMBO_SAVE+1 && !strcmp(rr_options.status,"Quick load uses it: move it here?"));
    key(SDL_SCANCODE_ESCAPE,1);key(SDL_SCANCODE_ESCAPE,0);
    assert(!rr_options.move_to && rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_F8 && rr_options.combo[RR_COMBO_LOAD].key[0]==SDL_SCANCODE_F9);
    rr_combo_start(RR_COMBO_SAVE,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_K,1);key(SDL_SCANCODE_K,0);
    assert(!rr_options.capture && rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_K && !rr_options.combo[RR_COMBO_SAVE].key[1]);
    assert(rr_ini_int(L"Fixture.Options",L"quick_save_key0",-1,rr_options.file)==SDL_SCANCODE_K);
    rr_combo_value(value,sizeof value,RR_COMBO_SAVE,false);assert(!strcmp(value,rr_keyboard_name(SDL_SCANCODE_K)));
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_K);
    /* the keyboard never waits a hold (the pad's quarter second is the pad's) */
    assert(rr_combo_hold_ms(RR_COMBO_SAVE,1)==0 && rr_combo_hold_ms(RR_COMBO_MODE,1)==0 && rr_combo_hold_ms(RR_COMBO_FRAME,1)==0);
    /* the entries gone (a save of before): F8 again; Previous look's Shift+F3 is two keys, either Shift */
    for (int i=0;i<3;++i) assert(rr_ini_erase(L"Fixture.Options",i==0?L"quick_save_key0":i==1?L"quick_save_key1":L"quick_save_key2",rr_options.file));
    assert(rr_ini_int(L"Fixture.Options",L"quick_save_key0",-7,rr_options.file)==-7);     /* gone, on Linux too (17 December 2026) */
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_F8);
    assert(rr_options.combo[RR_COMBO_BACK].key[0]==SDL_SCANCODE_LSHIFT && rr_options.combo[RR_COMBO_BACK].key[1]==SDL_SCANCODE_F3);
    key(SDL_SCANCODE_RSHIFT,1);assert(rr_keys_complete(&rr_options.combo[RR_COMBO_BACK],SDL_SCANCODE_F3)==2);key(SDL_SCANCODE_RSHIFT,0);
    assert(rr_keys_complete(&rr_options.combo[RR_COMBO_LOOK],SDL_SCANCODE_F3)==1 && !rr_keys_complete(&rr_options.combo[RR_COMBO_BACK],SDL_SCANCODE_F3));
    /* review of 16 December 2026, B1: Previous look (two keys by default) moved to one key comes back as that key alone; a stored value out
     * of range is left out and the rest packed from the first slot */
    rr_combo_start(RR_COMBO_BACK,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_K,1);key(SDL_SCANCODE_K,0);
    assert(rr_options.combo[RR_COMBO_BACK].key[0]==SDL_SCANCODE_K && !rr_options.combo[RR_COMBO_BACK].key[1]);
    rr_options_init(L"Fixture");
    assert(rr_options.combo[RR_COMBO_BACK].key[0]==SDL_SCANCODE_K && !rr_options.combo[RR_COMBO_BACK].key[1] && !rr_options.combo[RR_COMBO_BACK].key[2]);
    rr_ini_set(L"Fixture.Options",L"look_back_key0",L"99999",rr_options.file);rr_ini_set(L"Fixture.Options",L"look_back_key1",L"14",rr_options.file);
    rr_options_init(L"Fixture");
    assert(rr_options.combo[RR_COMBO_BACK].key[0]==14 && !rr_options.combo[RR_COMBO_BACK].key[1]);
    for (int i=0;i<3;++i) rr_ini_erase(L"Fixture.Options",i==0?L"look_back_key0":i==1?L"look_back_key1":L"look_back_key2",rr_options.file);
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_BACK].key[0]==SDL_SCANCODE_LSHIFT && rr_options.combo[RR_COMBO_BACK].key[1]==SDL_SCANCODE_F3);
    /* B3: Right Shift + F3 is Previous look's Left Shift + F3: asked, never taken beside it */
    rr_combo_start(RR_COMBO_SAVE,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_RSHIFT,1);key(SDL_SCANCODE_F3,1);key(SDL_SCANCODE_F3,0);key(SDL_SCANCODE_RSHIFT,0);
    assert(rr_options.move_to==RR_COMBO_SAVE+1 && !strcmp(rr_options.status,"Previous look uses it: move it here?"));
    key(SDL_SCANCODE_ESCAPE,1);key(SDL_SCANCODE_ESCAPE,0);assert(!rr_options.move_to && rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_F8);
    /* M1: the machines' own F5 and F11; M8: Options never on a key the menus read without Ctrl or Alt */
    rr_combo_start(RR_COMBO_SAVE,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_F5,1);key(SDL_SCANCODE_F5,0);
    assert(!strcmp(rr_options.status,"Reserved key or config unavailable") && rr_options.combo[RR_COMBO_SAVE].key[0]==SDL_SCANCODE_F8);
    rr_combo_start(RR_COMBO_OPTIONS,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);
    assert(!strcmp(rr_options.status,"Reserved key or config unavailable") && rr_options.combo[RR_COMBO_OPTIONS].key[0]==SDL_SCANCODE_F2);
    rr_combo_start(RR_COMBO_OPTIONS,false);key(SDL_SCANCODE_A,0);key(SDL_SCANCODE_LCTRL,1);key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);key(SDL_SCANCODE_LCTRL,0);
    assert(rr_options.combo[RR_COMBO_OPTIONS].key[0]==SDL_SCANCODE_LCTRL && rr_options.combo[RR_COMBO_OPTIONS].key[1]==SDL_SCANCODE_RETURN);
    rr_combo_clear(RR_COMBO_OPTIONS,false);
    for (int i=0;i<3;++i) rr_ini_erase(L"Fixture.Options",i==0?L"options_key0":i==1?L"options_key1":L"options_key2",rr_options.file);
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_OPTIONS].key[0]==SDL_SCANCODE_F2);
    rr_combo_clear(RR_COMBO_LOAD,false);assert(!rr_combo_set(RR_COMBO_LOAD,false));
    rr_options_init(L"Fixture");assert(!rr_combo_set(RR_COMBO_LOAD,false));      /* a stored 0: cleared, not the default */
    now_ms=40000;assert(!rr_options_quick_save(menu) && !rr_options_quick_load(menu));
    /* A gamepad combination equal to another one names that row and asks « move it here? » (Quit is on Back alone here): B, and any other
     * button or key, keeps both as they were. */
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_SAVE,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    assert(rr_options.capture==6);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    assert(!rr_options.capture && !rr_options.combo[RR_COMBO_SAVE].pad && !strcmp(rr_options.status,"Quit uses it: move it here?"));
    assert(rr_options.move_to==RR_COMBO_SAVE+1 && !strcmp(rr_combo_hint(RR_COMBO_SAVE,true),"Enter / A: move it here | Esc / B: keep"));
    button(8,SDL_CONTROLLER_BUTTON_B,1);button(8,SDL_CONTROLLER_BUTTON_B,0);
    assert(!rr_options.move_to && !rr_options.combo[RR_COMBO_SAVE].pad && rr_options.combo[0].pad==(1<<SDL_CONTROLLER_BUTTON_BACK) &&
           !strcmp(rr_options.status,"Nothing changed"));
    /* A moves it: Quit is freed, kept as such; the same with the keyboard (Quit on End asks Restart's Home) and back again. */
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_SAVE,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_BACK,0);assert(rr_options.move_to);
    button(8,SDL_CONTROLLER_BUTTON_A,1);button(8,SDL_CONTROLLER_BUTTON_A,0);
    assert(!rr_options.move_to && rr_options.combo[RR_COMBO_SAVE].pad==(1<<SDL_CONTROLLER_BUTTON_BACK) && !rr_options.combo[0].pad);
    assert(rr_ini_int(L"Fixture.Options",L"quit_pad",-1,rr_options.file)==0 &&
           rr_ini_int(L"Fixture.Options",L"quick_save_pad",-1,rr_options.file)==(1<<SDL_CONTROLLER_BUTTON_BACK));
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(0,false);key(SDL_SCANCODE_RETURN,0);
    key(SDL_SCANCODE_LALT,1);key(SDL_SCANCODE_I,1);key(SDL_SCANCODE_I,0);key(SDL_SCANCODE_LALT,0);assert(rr_options.move_to==1 && !strcmp(rr_options.status,"Restart uses it: move it here?"));
    key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);
    assert(!rr_options.move_to && rr_options.combo[0].key[1]==SDL_SCANCODE_I && !rr_options.combo[1].key[0]);
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(1,false);key(SDL_SCANCODE_RETURN,0);
    key(SDL_SCANCODE_LALT,1);key(SDL_SCANCODE_I,1);key(SDL_SCANCODE_I,0);key(SDL_SCANCODE_LALT,0);key(SDL_SCANCODE_RETURN,1);key(SDL_SCANCODE_RETURN,0);
    assert(!rr_options.combo[0].key[0] && rr_options.combo[1].key[1]==SDL_SCANCODE_I);
    /* The focus lost while the question waits: nothing moves. */
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(0,false);key(SDL_SCANCODE_RETURN,0);
    key(SDL_SCANCODE_LALT,1);key(SDL_SCANCODE_I,1);key(SDL_SCANCODE_I,0);key(SDL_SCANCODE_LALT,0);assert(rr_options.move_to==1);
    memset(&e,0,sizeof e);e.type=SDL_WINDOWEVENT;e.window.event=SDL_WINDOWEVENT_FOCUS_LOST;rr_options_event(&e,&menu,false);
    assert(!rr_options.move_to && !rr_options.combo[0].key[0] && rr_options.combo[1].key[1]==SDL_SCANCODE_I);
    memset(&e,0,sizeof e);e.type=SDL_WINDOWEVENT;e.window.event=SDL_WINDOWEVENT_FOCUS_GAINED;rr_options_event(&e,&menu,false);
    rr_combo_clear(RR_COMBO_SAVE,true);assert(!rr_options_quick_save(menu));
    /* Back+LB saves after a quarter of a second, once per hold; Back+RB loads after half a second. */
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_SAVE,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1);
    button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,0);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    assert(rr_options.combo[RR_COMBO_SAVE].pad==((1<<SDL_CONTROLLER_BUTTON_BACK)|(1<<SDL_CONTROLLER_BUTTON_LEFTSHOULDER)));
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_LOAD,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    assert(rr_options.capture==8);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,1);
    button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,0);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    assert(rr_options.combo[RR_COMBO_LOAD].pad==((1<<SDL_CONTROLLER_BUTTON_BACK)|(1<<SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)));
    now_ms=50000;assert(!rr_options_quick_save(menu));
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1);assert(!rr_options_quick_save(menu));
    now_ms=50249;assert(!rr_options_quick_save(menu));now_ms=50250;assert(rr_options_quick_save(menu));
    now_ms=52000;assert(!rr_options_quick_save(menu) && !rr_options_quick_load(menu));
    button(8,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,0);assert(!rr_options_quick_save(menu));
    button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,1);now_ms=52999;assert(!rr_options_quick_load(menu));
    now_ms=53498;assert(!rr_options_quick_load(menu));now_ms=53499;assert(rr_options_quick_load(menu));
    now_ms=56000;assert(!rr_options_quick_load(menu));
    button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,0);button(8,SDL_CONTROLLER_BUTTON_BACK,0);
    /* Issue 7, Screenshot: F10 without an entry, a press and once per press; not a key the kit uses alone; cleared it stays cleared; a pad
     * button. */
    assert(rr_options.combo[RR_COMBO_SHOT].key[0]==SDL_SCANCODE_F10 && !rr_options.combo[RR_COMBO_SHOT].pad);
    key(SDL_SCANCODE_F10,1);assert(rr_options_screenshot(0) && !rr_options_screenshot(0));
    key(SDL_SCANCODE_F10,0);assert(!rr_options_screenshot(0));
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(RR_COMBO_SHOT,false);key(SDL_SCANCODE_RETURN,0);key(SDL_SCANCODE_F5,1);key(SDL_SCANCODE_F5,0);
    assert(!rr_options.capture && !rr_options.move_to && rr_options.combo[RR_COMBO_SHOT].key[0]==SDL_SCANCODE_F10 &&
           !strcmp(rr_options.status,"Reserved key or config unavailable"));
    key(SDL_SCANCODE_RETURN,1);rr_combo_start(RR_COMBO_SHOT,false);key(SDL_SCANCODE_RETURN,0);key(SDL_SCANCODE_P,1);key(SDL_SCANCODE_P,0);
    assert(rr_options.combo[RR_COMBO_SHOT].key[0]==SDL_SCANCODE_P && rr_options_component(SDL_SCANCODE_P,-1));
    rr_combo_clear(RR_COMBO_SHOT,false);assert(!rr_options.combo[RR_COMBO_SHOT].key[0] && rr_ini_int(L"Fixture.Options",L"screenshot_key0",-1,rr_options.file)==0);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_SHOT,true);button(8,SDL_CONTROLLER_BUTTON_A,0);button(8,SDL_CONTROLLER_BUTTON_LEFTSTICK,1);button(8,SDL_CONTROLLER_BUTTON_LEFTSTICK,0);
    assert(rr_options.combo[RR_COMBO_SHOT].pad==(1<<SDL_CONTROLLER_BUTTON_LEFTSTICK) && !rr_options_screenshot(0));
    button(8,SDL_CONTROLLER_BUTTON_LEFTSTICK,1);assert(rr_options_screenshot(0) && !rr_options_screenshot(0));
    button(8,SDL_CONTROLLER_BUTTON_LEFTSTICK,0);rr_combo_clear(RR_COMBO_SHOT,true);assert(!rr_options_screenshot(0));
    /* Issue 8: a hold that was over says nothing more when it is let go; one let go too soon is told once, a brush is not. */
    assert(!rr_options_quick_load(menu) && !rr_options.let_go);
    button(8,SDL_CONTROLLER_BUTTON_BACK,1);button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,1);assert(!rr_options_quick_load(menu));
    now_ms=56040;button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,0);assert(!rr_options_quick_load(menu) && !rr_options.let_go);
    button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,1);assert(!rr_options_quick_load(menu));
    now_ms=56340;button(8,SDL_CONTROLLER_BUTTON_RIGHTSHOULDER,0);assert(!rr_options_quick_load(menu) && rr_options.let_go==RR_COMBO_LOAD+1);
    button(8,SDL_CONTROLLER_BUTTON_BACK,0);rr_options.let_go=0;assert(!rr_options_quick_load(menu) && !rr_options.let_go);
    assert(!strcmp(rr_combo_info[RR_COMBO_SAVE].hint,"Hold 0.25 s: quick save") && RR_COMBO_SAVE_MS==250 &&
           !strcmp(rr_combo_info[RR_COMBO_LOAD].hint,"Hold 0.5 s: quick load") && RR_COMBO_LOAD_MS==500 &&
           !strcmp(rr_combo_info[RR_COMBO_QUIT].hint,"Hold 0.5 s: quit") && rr_combo_info[RR_COMBO_QUIT].hold_ms==500 &&
           !strcmp(rr_combo_info[RR_COMBO_RESTART].hint,"Hold 0.5 s: restart") && rr_combo_info[RR_COMBO_RESTART].hold_ms==500 &&
           !strcmp(rr_combo_info[RR_COMBO_LOOK].hint,"Press: next look") && rr_combo_info[RR_COMBO_LOOK].hold_ms==0 &&
           !strcmp(rr_combo_info[RR_COMBO_MODE].hint,"Hold 0.25 s: next display mode") && rr_combo_info[RR_COMBO_MODE].hold_ms==250);      /* the hints say the real times */
    /* 1.7.5: L2 and R2 are axes in SDL: pulled past the threshold they are buttons, alone or in a combination, with a
     * hysteresis (released only under half the threshold). L2 alone loads; R2 + A saves. */
    /* 1.7.6: Fast forward and Max speed are on R2 and L2 by default; held R2 is fast forward at once, a press of L2 toggles the
     * maximum speed once per press; their keyboard rows are Tab and the backquote, fixed. */
    assert(rr_options.combo[RR_COMBO_FAST].pad==(int)RR_PAD_R2 && rr_options.combo[RR_COMBO_MAX].pad==(int)RR_PAD_L2);
    rr_combo_value(value,sizeof value,RR_COMBO_FAST,false);assert(!strcmp(value,rr_keyboard_name(SDL_SCANCODE_TAB)));
    rr_combo_value(value,sizeof value,RR_COMBO_MAX,true);assert(!strcmp(value,"L2"));
    now_ms=56500;assert(!rr_options_fast_forward(menu) && !rr_options_max_speed(menu));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,30000);assert(rr_options_fast_forward(menu));now_ms=56600;assert(rr_options_fast_forward(menu));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);assert(!rr_options_fast_forward(menu));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,30000);assert(rr_options_max_speed(menu));now_ms=57000;assert(!rr_options_max_speed(menu));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);assert(!rr_options_max_speed(menu));
    /* L2 for Quick load: Max speed has it, the question says so, Esc keeps it; cleared, Max speed leaves it free */
    const int load_before=rr_options.combo[RR_COMBO_LOAD].pad;
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_LOAD,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,30000);trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);
    assert(!rr_options.capture && rr_options.combo[RR_COMBO_LOAD].pad==load_before && !strcmp(rr_options.status,"Max speed uses it: move it here?"));
    key(SDL_SCANCODE_ESCAPE,1);key(SDL_SCANCODE_ESCAPE,0);assert(!rr_options.move_to && rr_options.combo[RR_COMBO_MAX].pad==(int)RR_PAD_L2);
    rr_combo_clear(RR_COMBO_MAX,true);assert(!rr_options.combo[RR_COMBO_MAX].pad);
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_LOAD,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,12000);assert(rr_options.capture==8 && !rr_options.pending_pad);   /* not yet */
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,30000);assert(rr_options.pending_pad==RR_PAD_L2);
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,9000);assert(rr_options.capture);               /* still held: hysteresis */
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,0);
    assert(!rr_options.capture && rr_options.combo[RR_COMBO_LOAD].pad==(int)RR_PAD_L2);
    rr_combo_value(value,sizeof value,RR_COMBO_LOAD,true);assert(!strcmp(value,"L2"));
    button(8,SDL_CONTROLLER_BUTTON_A,1);rr_combo_start(RR_COMBO_SAVE,true);button(8,SDL_CONTROLLER_BUTTON_A,0);
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);button(8,SDL_CONTROLLER_BUTTON_A,1);
    button(8,SDL_CONTROLLER_BUTTON_A,0);trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);
    assert(rr_options.combo[RR_COMBO_SAVE].pad==(int)((1u<<SDL_CONTROLLER_BUTTON_A)|RR_PAD_R2));
    rr_combo_value(value,sizeof value,RR_COMBO_SAVE,true);assert(!strcmp(value,"A + R2"));
    now_ms=59000;assert(!rr_options_quick_load(menu));     /* nothing held: the capture's suppression ends, as at the next frame */
    now_ms=60000;trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,20000);assert(!rr_options_quick_load(menu));
    now_ms=60300;trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,10000);assert(!rr_options_quick_load(menu));  /* half-released: held */
    now_ms=60500;assert(rr_options_quick_load(menu));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERLEFT,5000);now_ms=63000;assert(!rr_options_quick_load(menu));
    trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);now_ms=64000;assert(!rr_options_quick_save(menu));   /* R2 alone: no */
    button(8,SDL_CONTROLLER_BUTTON_A,1);assert(!rr_options_quick_save(menu));now_ms=64249;assert(!rr_options_quick_save(menu));
    now_ms=64250;assert(rr_options_quick_save(menu));
    button(8,SDL_CONTROLLER_BUTTON_A,0);trigger(8,SDL_CONTROLLER_AXIS_TRIGGERRIGHT,0);
    rr_options_init(L"Fixture");assert(rr_options.combo[RR_COMBO_LOAD].pad==(int)RR_PAD_L2);
    /* Kept in the file under their own entries; cleared, they stay unassigned. */
    rr_options_init(L"Fixture");
    assert(rr_options.combo[RR_COMBO_SAVE].pad==(int)((1u<<SDL_CONTROLLER_BUTTON_A)|RR_PAD_R2));
    assert(rr_ini_int(L"Fixture.Options",L"quick_load_pad",0,rr_options.file)==(int)RR_PAD_L2);
    rr_combo_clear(RR_COMBO_SAVE,true);rr_options_init(L"Fixture");assert(!rr_options.combo[RR_COMBO_SAVE].pad);
    rr_remove(rr_options.file);
}
/* The sound controls of every console (decision D12): volume, mute, the speed hold and the output device, all in the one stage that
 * every console's PCM goes through. */
static void sound_controls(void) {
    rr_options_init(L"Fixture");rr_mkdir(rr_options.dir);rr_remove(rr_options.file);rr_options_init(L"Fixture");
    int16_t original[256],pcm[256];
    for(int i=0;i<256;++i)original[i]=(int16_t)((i*389)%30000-15000);
    /* The defaults leave the samples byte for byte, filter or not. */
    memcpy(pcm,original,sizeof pcm);rr_options_audio(pcm,128,2,0,48000);assert(!memcmp(pcm,original,sizeof pcm));
    /* 50% halves, 200% doubles and clamps, 0 is silence. */
    SDL_AtomicSet(&rr_options.volume,50);memcpy(pcm,original,sizeof pcm);rr_options_audio(pcm,128,2,0,48000);
    for(int i=0;i<256;++i)assert(pcm[i]==original[i]*50/100);
    SDL_AtomicSet(&rr_options.volume,200);memcpy(pcm,original,sizeof pcm);rr_options_audio(pcm,128,2,0,48000);
    for(int i=0;i<256;++i){int v=original[i]*2;assert(pcm[i]==(v>32767?32767:v<-32768?-32768:v));}
    SDL_AtomicSet(&rr_options.volume,0);memcpy(pcm,original,sizeof pcm);rr_options_audio(pcm,128,2,0,48000);
    for(int i=0;i<256;++i)assert(!pcm[i]);
    /* Floating point output (the device format F32), mono too. */
    float real[64];for(int i=0;i<64;++i)real[i]=(i&1)?.75f:-.25f;
    SDL_AtomicSet(&rr_options.volume,200);rr_options_audio(real,64,1,1,48000);
    for(int i=0;i<64;++i)assert(real[i]==((i&1)?1.0f:-.5f));
    /* Mute and the hold are silence, whatever the volume; only the samples asked for are written. */
    SDL_AtomicSet(&rr_options.volume,100);
    memcpy(pcm,original,sizeof pcm);assert(rr_sound_toggle_mute() && rr_sound_muted());rr_options_audio(pcm,100,2,0,48000);
    for(int i=0;i<200;++i)assert(!pcm[i]);
    assert(pcm[200]==original[200]);
    assert(!rr_sound_toggle_mute());memcpy(pcm,original,sizeof pcm);rr_options_audio(pcm,128,2,0,48000);assert(!memcmp(pcm,original,sizeof pcm));
    SDL_AtomicSet(&rr_options.speed_held,1);rr_options_audio(pcm,128,2,0,48000);
    for(int i=0;i<256;++i)assert(!pcm[i]);
    SDL_AtomicSet(&rr_options.speed_held,0);
    /* Volume and mute are kept in [Fixture.Options], 0..200. */
    rr_sound_set_volume(80);assert(rr_ini_int(rr_options.section,L"audio_volume",-1,rr_options.file)==80);
    rr_sound_set_volume(500);assert(rr_sound_volume()==200);
    rr_sound_toggle_mute();assert(rr_ini_int(rr_options.section,L"audio_muted",-1,rr_options.file)==1);
    rr_sound_load(130,1,"Some Speakers");
    assert(rr_sound_volume()==130 && rr_sound_muted() && !strcmp(rr_sound_device(),"Some Speakers"));
    rr_sound_load(-5,0,NULL);assert(!rr_sound_volume() && !rr_sound_muted() && !rr_sound_device()[0]);
    rr_sound_load(100,0,"");
    /* The options rows: Volume steps by ten and wraps, M is a key row, the device row reports its name. */
    RrOptionRows d=fixture_rows();
    assert(d.keys[2]==RR_ROW_VOLUME && d.keys[3]==SDL_SCANCODE_M && d.keys[4]==RR_ROW_DEVICE);
    rr_options.row=2;rr_sound_set_volume(100);
    assert(page_key(&d,SDL_SCANCODE_RETURN)==-1 && rr_sound_volume()==110);
    assert(page_key(&d,SDL_SCANCODE_MINUS)==-1 && page_key(&d,SDL_SCANCODE_MINUS)==-1 && rr_sound_volume()==90);
    rr_sound_set_volume(200);assert(page_key(&d,SDL_SCANCODE_RETURN)==-1 && !rr_sound_volume());
    assert(page_key(&d,SDL_SCANCODE_MINUS)==-1 && rr_sound_volume()==200);
    rr_sound_set_volume(100);
    rr_options.row=3;assert(page_key(&d,SDL_SCANCODE_RETURN)==SDL_SCANCODE_M && page_key(&d,SDL_SCANCODE_MINUS)==-1);
    /* The device: without the audio subsystem the cycle has only the system default; a stored name shows (ASCII only). */
    unsigned serial=rr_sound_device_serial();
    rr_sound_set_device("Speakers \xc3\xa9");assert(rr_sound_device_serial()==serial+1);
    char label[100];rr_sound_device_label(label,sizeof label);assert(!strcmp(label,"Speakers \xc3\xa9"));
    rr_options.row=4;assert(page_key(&d,SDL_SCANCODE_RETURN)==-1 && !rr_sound_device()[0]);
    rr_sound_device_label(label,sizeof label);assert(!strcmp(label,"System default"));
    rr_sound_set_device("Kept");rr_sound_set_volume(200);rr_options_init(L"Fixture");rr_sound_load(100,0,"");
    assert(rr_ini_int(rr_options.section,L"audio_volume",-1,rr_options.file)==200);
    wchar_t stored[300];rr_ini_get(rr_options.section,L"audio_device",L"?",stored,300,rr_options.file);assert(!wcscmp(stored,L"Kept"));
    rr_remove(rr_options.file);
    /* A preferences file that cannot be written (a read-only install) never blocks a choice: it applies, and the page says so. */
    rr_options.file[0]=rr_options.base[0]=0;
    serial=rr_sound_device_serial();
    rr_sound_set_device("Elsewhere");
    assert(!strcmp(rr_sound_device(),"Elsewhere") && rr_sound_device_serial()==serial+1 && !strcmp(rr_options.status,rr_tr("Config unavailable")));
    rr_options.status[0]=0;rr_sound_set_volume(40);
    assert(rr_sound_volume()==40 && !strcmp(rr_options.status,rr_tr("Config unavailable")));
    assert(rr_sound_toggle_mute() && rr_sound_muted());
}
/* F2 pages: control pages, an optional gun page, then the options. */
static void pages(void) {
    RrPages gun={4,1},plain={2,0};int control=-1;
    assert(rr_pages_count(gun)==6 && rr_pages_count(plain)==3);
    assert(rr_pages_index(gun,RR_CONTROLS_MENU,3)==3 && rr_pages_index(gun,RR_GUN_MENU,0)==4 &&
           rr_pages_index(gun,RR_OPTIONS_MENU,0)==5 && rr_pages_index(plain,RR_OPTIONS_MENU,0)==2);
    assert(rr_pages_goto(gun,2,&control)==RR_CONTROLS_MENU && control==2);
    assert(rr_pages_goto(gun,4,&control)==RR_GUN_MENU && !control);
    assert(rr_pages_goto(gun,6,&control)==RR_CONTROLS_MENU && !control);
    RrPages two={2,2};      /* D46: a gun's page, then the DIP switches */
    assert(rr_pages_count(two)==5 && rr_pages_goto(two,2,&control)==RR_GUN_MENU && control==0 && rr_pages_goto(two,3,&control)==RR_GUN_MENU && control==1);
    assert(rr_pages_index(two,RR_GUN_MENU,1)==3 && rr_pages_index(two,RR_OPTIONS_MENU,0)==4 && rr_pages_goto(two,4,&control)==RR_OPTIONS_MENU);
    assert(rr_pages_goto(gun,-1,&control)==RR_OPTIONS_MENU && rr_pages_goto(plain,-1,&control)==RR_OPTIONS_MENU);
    assert(rr_pages_goto(plain,2,&control)==RR_OPTIONS_MENU && rr_pages_goto(plain,1,&control)==RR_CONTROLS_MENU && control==1);
    SDL_Event e;memset(&e,0,sizeof e);e.type=SDL_KEYDOWN;
    e.key.keysym.scancode=SDL_SCANCODE_TAB;assert(rr_pages_step(&e)==1);
    e.key.keysym.mod=KMOD_LSHIFT;assert(rr_pages_step(&e)==-1);
    e.key.keysym.mod=0;e.key.keysym.scancode=SDL_SCANCODE_LEFT;assert(rr_pages_step(&e)==-1);
    e.key.repeat=1;assert(!rr_pages_step(&e));
    memset(&e,0,sizeof e);e.type=SDL_CONTROLLERBUTTONDOWN;e.cbutton.button=SDL_CONTROLLER_BUTTON_RIGHTSHOULDER;
    assert(rr_pages_step(&e)==1);e.cbutton.button=SDL_CONTROLLER_BUTTON_DPAD_LEFT;assert(rr_pages_step(&e)==-1);
    e.cbutton.button=SDL_CONTROLLER_BUTTON_A;assert(!rr_pages_step(&e));
    /* Function-key rows return their key; Up/Down only move the selection. */
    RrOptionRows d;d.count=0;
    rr_option_row(&d,SDL_SCANCODE_F3,"F3 Filter: %s",rr_option_filter_name(3));
    rr_option_row(&d,SDL_SCANCODE_F12,"%s","F12 Record fallback hints: ON");
    rr_option_shared_rows(&d);
    assert(d.count==6 && !strcmp(d.text[0],"F3 Filter: Strong scanlines") && d.keys[2]==RR_ROW_AUDIO &&
           !strncmp(d.text[2],"Audio filter: ",14));
    rr_options.row=0;memset(&e,0,sizeof e);e.type=SDL_KEYDOWN;
    e.key.keysym.scancode=SDL_SCANCODE_DOWN;assert(rr_option_page_event(&e,&d)==-1 && rr_options.row==1);
    e.key.keysym.scancode=SDL_SCANCODE_RETURN;assert(rr_option_page_event(&e,&d)==SDL_SCANCODE_F12);
    e.key.keysym.scancode=SDL_SCANCODE_RIGHT;assert(!rr_option_page_event(&e,&d));
    memset(&e,0,sizeof e);e.type=SDL_CONTROLLERBUTTONDOWN;e.cbutton.button=SDL_CONTROLLER_BUTTON_DPAD_UP;
    assert(rr_option_page_event(&e,&d)==-1 && !rr_options.row);
    e.cbutton.button=SDL_CONTROLLER_BUTTON_A;assert(rr_option_page_event(&e,&d)==SDL_SCANCODE_F3);
}
/* Computers: F1-F10 go to the guest by default (R26, Arthur 6 December 2026), Ctrl+F1-F12, F11 and F12 stay Retro-Recomp's. */
static void computer_keys(void) {
    rr_options_init(L"Fixture");rr_remove(rr_options.file);rr_options_init(L"Fixture");
    RrOptionRows d=fixture_rows();
    assert(d.count==5 && rr_options_host_fkey(SDL_SCANCODE_F3,KMOD_NONE,false));      /* a console: no row, every function key is the host's */
    rr_options_keyboard("X68000",10);d=fixture_rows();
    assert(d.count==6 && d.keys[5]==RR_ROW_FKEYS && !strcmp(d.text[5],"F1-F10 keys: X68000") && rr_options.fkeys_machine);
    for(int k=SDL_SCANCODE_F1;k<=SDL_SCANCODE_F10;++k) {
        assert(!rr_options_host_fkey(k,KMOD_NONE,false) && rr_options_host_fkey(k,KMOD_LCTRL,false));
        assert(rr_options_host_fkey(k,KMOD_NONE,true) && !rr_options_host_fkey(k,(SDL_Keymod)(KMOD_LCTRL|KMOD_LALT),false));
    }
    assert(rr_options_host_fkey(SDL_SCANCODE_F11,KMOD_NONE,false) && rr_options_host_fkey(SDL_SCANCODE_F12,KMOD_NONE,false));
    assert(!rr_options_host_fkey(SDL_SCANCODE_A,KMOD_LCTRL,false));
    open_options();rr_options.row=5;assert(page_key(&d,SDL_SCANCODE_RETURN)==-1);       /* the row gives them back to Retro-Recomp, and it is kept */
    assert(!rr_options.fkeys_machine && menu==RR_OPTIONS_MENU);
    d=fixture_rows();assert(!strcmp(d.text[5],"F1-F10 keys: Retro-Recomp"));
    for(int k=SDL_SCANCODE_F1;k<=SDL_SCANCODE_F12;++k)assert(rr_options_host_fkey(k,KMOD_NONE,false));
    rr_options_keyboard("X68000",10);assert(!rr_options.fkeys_machine && rr_options_host_fkey(SDL_SCANCODE_F2,KMOD_NONE,false));
    assert(page_key(&d,SDL_SCANCODE_RETURN)==-1 && rr_options.fkeys_machine);           /* and back */
    menu=0;
    rr_options_init(L"Fixture");assert(!rr_options.fkeys && rr_options_host_fkey(SDL_SCANCODE_F2,KMOD_NONE,false));
    rr_options_keyboard("X68000",10);assert(rr_options.fkeys_machine && !rr_options_host_fkey(SDL_SCANCODE_F2,KMOD_NONE,false));
}
static void pads(void) {
    RrPlayerPads *p=rr_player_pads_open();assert(p);
    int32_t values[12];int baseline=rr_player_pads_poll(p,values);
    int i=SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,SDL_CONTROLLER_AXIS_MAX,SDL_CONTROLLER_BUTTON_MAX,0);
    assert(i>=0);SDL_Joystick *j=SDL_JoystickOpen(i);assert(j);
    assert(rr_player_pads_poll(p,values)==baseline+1);
    int slot=-1;
    for(int k=0;k<4;++k)if(p->pad[k] && SDL_GameControllerGetJoystick(p->pad[k])==j)slot=k;
    assert(slot>=0);
    assert(SDL_JoystickSetVirtualButton(j,SDL_CONTROLLER_BUTTON_A,1)==0);
    assert(SDL_JoystickSetVirtualAxis(j,SDL_CONTROLLER_AXIS_LEFTY,-25000)==0);
    assert(rr_player_pads_poll(p,values)==baseline+1);assert(values[slot*3]&1);assert(values[slot*3+2]==-25000);
    SDL_JoystickClose(j);SDL_JoystickDetachVirtual(i);
    assert(rr_player_pads_poll(p,values)==baseline);assert(!values[slot*3] && !values[slot*3+2]);
    rr_player_pads_close(p);
}
/* D36 (docs/HOST_KIT.md): a game's custom settings. The host hands its profile and the base file; every option is read from
 * and written to the profile, except the output device (this PC's), which goes to the base file; the base file's bytes do
 * not move otherwise. A profile deleted during play (the kit's write-ready step says no) is refused, never recreated. */
static size_t file_bytes(const wchar_t *path, char *out, size_t cap) {
    FILE *f=rr_fopen(path,L"rb");if(!f)return 0;size_t n=fread(out,1,cap,f);fclose(f);return n;
}
static bool profile_gone(void) {return false;}
static void profiles(void) {
    rr_options_init(L"Fixture");rr_mkdir(rr_options.dir);
    wchar_t base[32768],dir[32768],profile[32768];
    rr_wide_copy(base,32768,rr_options.file);rr_wide_copy(dir,32768,rr_options.dir);
    rr_wide_copy(profile,32768,dir);rr_wide_append(profile,32768,RR_SLASH_W L"profiles");rr_mkdir(profile);
    rr_wide_append(profile,32768,RR_SLASH_W L"Fixture game.ini");
    rr_remove(base);rr_remove(profile);
    rr_ini_set(L"Fixture.Options",L"quit_pad",L"1",base);rr_ini_set(L"Fixture.Options",L"audio_filter",L"0",base);
    rr_ini_set(L"Fixture.Options",L"audio_device",L"Base speakers",base);
    rr_ini_set(L"Fixture.Options",L"quit_pad",L"2",profile);rr_ini_set(L"Fixture.Options",L"audio_filter",L"2",profile);
    rr_ini_set(L"Fixture.Options",L"unknown_later",L"7",profile);
    static char before[65536],after[65536];
    const size_t size=file_bytes(base,before,sizeof before);assert(size>0);
    rr_options_init_in(L"Fixture",profile,base,NULL,NULL);
    assert(rr_options.combo[RR_COMBO_SHOT].key[0]==SDL_SCANCODE_F10);      /* no entry: the default; not where Quit already has that key */
    rr_ini_set(L"Fixture.Options",L"quit_key0",L"224",profile);rr_ini_set(L"Fixture.Options",L"quit_key1",L"67",profile);
    assert(SDL_SCANCODE_F10==67 && SDL_SCANCODE_LCTRL==224);         /* Quit on Ctrl + F10 (a key alone needs Ctrl or Alt since 15 December 2026) */
    rr_options_init_in(L"Fixture",profile,base,NULL,NULL);
    assert(rr_options.combo[0].key[1]==SDL_SCANCODE_F10 && !rr_options.combo[RR_COMBO_SHOT].key[0]);
    rr_ini_set(L"Fixture.Options",L"quit_key0",L"0",profile);rr_ini_set(L"Fixture.Options",L"quit_key1",L"0",profile);
    rr_options_init_in(L"Fixture",profile,base,NULL,NULL);
    assert(!wcscmp(rr_options.file,profile) && !wcscmp(rr_options.base,base));
    assert(rr_options.combo[RR_COMBO_QUIT].pad==2 && SDL_AtomicGet(&rr_options.audio_mode)==2);
    /* an older profile: a key it lacks takes the default, not the base file's value */
    assert(rr_options.combo[RR_COMBO_RESTART].pad==(int)RR_OPTIONS_RESTART_PAD);
    rr_sound_set_volume(70);rr_sound_toggle_mute();
    assert(rr_ini_int(L"Fixture.Options",L"audio_volume",-1,profile)==70 && rr_ini_int(L"Fixture.Options",L"audio_muted",-1,profile)==1);
    rr_combo_clear(RR_COMBO_QUIT,true);
    assert(rr_ini_int(L"Fixture.Options",L"quit_pad",-1,profile)==0);
    assert(rr_ini_int(L"Fixture.Options",L"unknown_later",-1,profile)==7);    /* unknown keys are kept */
    assert(file_bytes(base,after,sizeof after)==size && !memcmp(before,after,size));
    /* the output device: the base file only */
    rr_sound_set_device("Profile speakers");
    wchar_t stored[300];
    rr_ini_get(L"Fixture.Options",L"audio_device",L"?",stored,300,base);assert(!wcscmp(stored,L"Profile speakers"));
    rr_ini_get(L"Fixture.Options",L"audio_device",L"?",stored,300,profile);assert(!wcscmp(stored,L"?"));
    /* the profile went away during play: refused, "Config unavailable", nothing recreated, the base file untouched */
    const size_t base_now=file_bytes(base,before,sizeof before);
    rr_remove(profile);
    rr_options_init_in(L"Fixture",profile,base,profile_gone,NULL);
    rr_options.status[0]=0;rr_sound_set_volume(30);
    assert(rr_sound_volume()==30 && !strcmp(rr_options.status,rr_tr("Config unavailable")) && !rr_exists(profile));
    assert(file_bytes(base,after,sizeof after)==base_now && !memcmp(before,after,base_now));
    /* no profile: the base file twice, as before */
    rr_options_init_in(L"Fixture",base,base,NULL,NULL);
    assert(!wcscmp(rr_options.file,base) && rr_options.combo[RR_COMBO_QUIT].pad==1);
    rr_remove(base);
    wchar_t folder[32768];rr_wide_copy(folder,32768,dir);rr_wide_append(folder,32768,RR_SLASH_W L"profiles");
#ifdef _WIN32
    RemoveDirectoryW(folder);
#endif
}
int main(void) {
    SDL_SetMainReady();assert(SDL_Init(0)==0);
    pads(); /* Tk has no SDL video window: exercise exactly that lifetime. */
    assert(SDL_InitSubSystem(SDL_INIT_VIDEO|SDL_INIT_GAMECONTROLLER)==0);
    sound();sound_controls();chords();nested();views();review();third();frame_keys();pages();rows_survive_copy();computer_keys();profiles();
    SDL_Window *win=SDL_CreateWindow("Options fixture",0,0,768,576,SDL_WINDOW_HIDDEN);assert(win);
    SDL_Renderer *ren=SDL_CreateRenderer(win,-1,SDL_RENDERER_SOFTWARE);assert(ren);assert(rr_menu_init(ren));
    SDL_Surface *image=SDL_CreateRGBSurfaceWithFormat(0,768,576,32,SDL_PIXELFORMAT_ARGB8888);assert(image);
    RrOptionRows d;d.count=0;
    rr_option_row(&d,SDL_SCANCODE_F3,"F3 Filter: %s",rr_option_filter_name(1));
    rr_option_row(&d,SDL_SCANCODE_F4,"F4 Display: %s",rr_option_mode_name(2));
    rr_option_shared_rows(&d);
    rr_option_page_draw(ren,&d,5,6);SDL_RenderPresent(ren);
    assert(SDL_RenderReadPixels(ren,NULL,image->format->format,image->pixels,image->pitch)==0);
    assert(SDL_SaveBMP(image,"options.bmp")==0);
    /* 1.7.5: a row with an icon has it at x = 18 and its text from x = 30; a row without (-1) keeps its text at x = 16. The
     * filter icon's top row is all line (gold); left of it the selected row's box shows. */
    Uint32 *pixel=(Uint32*)image->pixels;int stride=image->pitch/4;
#define RR_AT(x,y) (pixel[((y)*3+1)*stride+(x)*3+1]&0xffffff)
    assert(RR_AT(18,RR_MENU_FIRST_LINE)!=0xefc64f);
    d.icons[0]=RR_ICON_ROW_FILTER;
    rr_option_page_draw(ren,&d,5,6);SDL_RenderPresent(ren);
    assert(SDL_RenderReadPixels(ren,NULL,image->format->format,image->pixels,image->pitch)==0);
    assert(RR_AT(18,RR_MENU_FIRST_LINE)==0xefc64f && RR_AT(26,RR_MENU_FIRST_LINE)==0xefc64f);
    assert(RR_AT(16,RR_MENU_FIRST_LINE+4)==0x51442a);
#undef RR_AT
    SDL_FreeSurface(image);
    rr_menu_shutdown();SDL_DestroyRenderer(ren);SDL_DestroyWindow(win);SDL_Quit();
    puts("PASS: byte-exact audio bypass, optional tone filters, persistent single keys/buttons and chords, focus/disconnect and virtual controller.");return 0;
}
