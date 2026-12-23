/* Original Retro-Recomp SDL input harness, MIT. Includes the actual frontend
 * translation unit (and with it the host kit's adapter) so the static input
 * callbacks are exercised, never a copy; the kit's shell is linked beside it.
 * Virtual gamepads and SDL events are real SDL APIs; the keyboard state is
 * written into SDL's own array (SDL_PushEvent does not change OS keys). */
#include <SDL.h>
#define main rr_unused_frontend_main
#define RR_X68K_PAD_KEYS_CHECK 1     /* compile the adapter's reader of a game's reviewed pad keys (Pinball Pinball) */
#define RR_X68K_SESSION_KEYS_CHECK 1 /* compile what a seat sends in a session (key_places_of), for the layout checks */
/* The seat's keyboard layout. SDL 2 has no public call to change it, so every layout call of the frontend and its adapter goes
 * through these two: SDL's own answer, unless a check puts in a layout of its own (seat_layout_on), so that the real code reads
 * as on a US or an AZERTY seat (independent review of spec/x68-session-keys, 7 December 2026). */
static SDL_Scancode harness_scan_of(SDL_Keycode key);
static SDL_Keycode harness_key_of(SDL_Scancode scan);
#define SDL_GetScancodeFromKey harness_scan_of
#define SDL_GetKeyFromScancode harness_key_of
#include "../native/x68000_reference/reference_host.c"
/* The kit functions the harness drives directly (clang refuses implicit declarations). */
#include "hostkit/hostkit_internal.h"
#undef SDL_GetScancodeFromKey
#undef SDL_GetKeyFromScancode
#undef main
static unsigned checks,failures;
static bool harness_running=true;
static void check(int okay,const char*name){checks++;if(!okay){failures++;fprintf(stderr,"FAIL: %s\n",name);}}
static Uint8 *held(void){return (Uint8*)SDL_GetKeyboardState(NULL);}
static void release_all(void){memset(held(),0,SDL_NUM_SCANCODES);}
/* What the kit does at the top of a loop iteration: events first (the machine's hook, then hot-plug), then the pad words. */
static void drain(void){
    SDL_Event e;
    while(SDL_PollEvent(&e)){
        if(rrhk_adapter()->event(&e,&harness_running))continue;
        if(e.type==SDL_CONTROLLERDEVICEADDED||e.type==SDL_CONTROLLERDEVICEREMOVED)rrhk_open_pads();
    }
}
static void sample(void){
    rrc_pads(input_focus?rrhk_pad_word(0,input_frame):0,input_focus?rrhk_pad_word(1,input_frame):0);
    fast_forward=rrhk_adapter()->fast_forward();
    frame_number++;input_poll();
}
static void next(void){drain();sample();}
static void key_event(SDL_Keycode sym,SDL_Keymod mods){SDL_Event e;memset(&e,0,sizeof(e));e.type=SDL_KEYDOWN;e.key.type=SDL_KEYDOWN;e.key.state=SDL_PRESSED;e.key.keysym.sym=sym;e.key.keysym.scancode=SDL_GetScancodeFromKey(sym);e.key.keysym.mod=mods;SDL_PushEvent(&e);next();}
static void focus_event(unsigned kind){SDL_Event e;memset(&e,0,sizeof(e));e.type=SDL_WINDOWEVENT;e.window.event=(Uint8)kind;SDL_PushEvent(&e);next();}
static SDL_JoystickID instance(unsigned p){return rrhk_ui()->pads[p]?SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk_ui()->pads[p])):-1;}
static int joy(unsigned port,unsigned id){return input_state(port,RETRO_DEVICE_JOYPAD,0,id);}
static int guest_key(unsigned id){return input_state(0,RETRO_DEVICE_KEYBOARD,0,id);}
/* Two layouts of our own for key_places.h, by the key each place types without Shift: a US keyboard, and a French AZERTY one whose
 * digit row stays digits (as SDL keeps it). Pinball Pinball's player had no « / » on his French keyboard (7 December 2026). */
static SDL_Keycode key_at[SDL_NUM_SCANCODES];
static void layout_us(void){
    static const struct{SDL_Scancode scan;char key;} signs[]={{SDL_SCANCODE_MINUS,'-'},{SDL_SCANCODE_EQUALS,'='},{SDL_SCANCODE_LEFTBRACKET,'['},
        {SDL_SCANCODE_RIGHTBRACKET,']'},{SDL_SCANCODE_BACKSLASH,'\\'},{SDL_SCANCODE_SEMICOLON,';'},{SDL_SCANCODE_APOSTROPHE,'\''},
        {SDL_SCANCODE_GRAVE,'`'},{SDL_SCANCODE_COMMA,','},{SDL_SCANCODE_PERIOD,'.'},{SDL_SCANCODE_SLASH,'/'}};
    unsigned i;memset(key_at,0,sizeof key_at);
    for(i=0;i<26;i++)key_at[SDL_SCANCODE_A+i]='a'+i;
    for(i=0;i<9;i++)key_at[SDL_SCANCODE_1+i]='1'+i;
    key_at[SDL_SCANCODE_0]='0';
    for(i=0;i<sizeof signs/sizeof signs[0];i++)key_at[signs[i].scan]=signs[i].key;
    /* the keys every layout keeps (SDL gives them the same keycode everywhere) */
    key_at[SDL_SCANCODE_RETURN]=SDLK_RETURN;key_at[SDL_SCANCODE_ESCAPE]=SDLK_ESCAPE;key_at[SDL_SCANCODE_BACKSPACE]=SDLK_BACKSPACE;
    key_at[SDL_SCANCODE_TAB]=SDLK_TAB;key_at[SDL_SCANCODE_SPACE]=SDLK_SPACE;
}
static void layout_fr(void){
    layout_us();
    key_at[SDL_SCANCODE_Q]='a';key_at[SDL_SCANCODE_A]='q';key_at[SDL_SCANCODE_W]='z';key_at[SDL_SCANCODE_Z]='w';
    key_at[SDL_SCANCODE_M]=',';key_at[SDL_SCANCODE_SEMICOLON]='m';key_at[SDL_SCANCODE_COMMA]=';';key_at[SDL_SCANCODE_PERIOD]=':';
    key_at[SDL_SCANCODE_SLASH]='!';key_at[SDL_SCANCODE_GRAVE]=178;key_at[SDL_SCANCODE_MINUS]=')';key_at[SDL_SCANCODE_LEFTBRACKET]='^';
    key_at[SDL_SCANCODE_RIGHTBRACKET]='$';key_at[SDL_SCANCODE_APOSTROPHE]=249;key_at[SDL_SCANCODE_BACKSLASH]='*';
}
static SDL_Keycode fake_key_of(SDL_Scancode scan){return key_at[scan];}
static SDL_Scancode fake_scan_of(SDL_Keycode key){
    int scan;for(scan=1;scan<SDL_NUM_SCANCODES;scan++)if(key_at[scan]==key)return (SDL_Scancode)scan;
    return SDL_SCANCODE_UNKNOWN;
}
static int seat_layout_on;
static SDL_Scancode harness_scan_of(SDL_Keycode key){return seat_layout_on?fake_scan_of(key):SDL_GetScancodeFromKey(key);}
static SDL_Keycode harness_key_of(SDL_Scancode scan){return seat_layout_on?fake_key_of(scan):SDL_GetKeyFromScancode(scan);}
static SDL_Scancode printable(unsigned id){return rr_x68k_printable_scan(id,fake_scan_of,fake_key_of);}
static void sign_place_checks(void){
    layout_us();
    check(printable(RETROK_SLASH)==SDL_SCANCODE_SLASH&&printable(RETROK_PERIOD)==SDL_SCANCODE_PERIOD&&printable(RETROK_z)==SDL_SCANCODE_Z,
          "on a US keyboard every sign and letter is the key that types it");
    layout_fr();
    check(printable(RETROK_SLASH)==SDL_SCANCODE_SLASH,"on AZERTY « / » is read on « ! », the X68000's own place for it");
    check(printable(RETROK_PERIOD)==SDL_SCANCODE_PERIOD&&printable(RETROK_MINUS)==SDL_SCANCODE_MINUS&&printable(RETROK_QUOTE)==SDL_SCANCODE_APOSTROPHE,
          "on AZERTY « . », « - » and « ' » (Shift or the digit row there) are read at their US places");
    check(printable(RETROK_SEMICOLON)==SDL_SCANCODE_COMMA&&printable(RETROK_COMMA)==SDL_SCANCODE_M&&printable(RETROK_m)==SDL_SCANCODE_SEMICOLON&&
          printable(RETROK_z)==SDL_SCANCODE_W&&printable(RETROK_EQUALS)==SDL_SCANCODE_EQUALS,
          "on AZERTY a sign or letter the layout types stays where it is printed");
    key_at[SDL_SCANCODE_SLASH]='q';key_at[SDL_SCANCODE_A]=0;
    check(printable(RETROK_SLASH)==SDL_SCANCODE_UNKNOWN&&printable(RETROK_q)==SDL_SCANCODE_SLASH,
          "a sign's US place that types a letter the X68000 reads is left to that letter");
}
/* Pinball Pinball's reviewed keys (native/x68000_reference/pad_keys.json), as the converter writes them into the payload. */
static void pinball_pad_key_checks(void){
    const uint8_t *keys=x_pad_key_defaults("Button A\tZ\nButton B\t_\nKey 3\tZ\nKey 4\t_\nKey 1\tSH\nStart\tSPC\n");
    unsigned p,kept=0,a;
    check(keys!=NULL,"a game's reviewed pad keys are read");
    if(!keys)return;
    for(p=0;p<2;p++)
        check(keys[p*X_ACTIONS+X_A]==SDL_SCANCODE_Z&&keys[p*X_ACTIONS+X_B]==SDL_SCANCODE_INTERNATIONAL1&&
              keys[p*X_ACTIONS+X_KEY1+2]==SDL_SCANCODE_Z&&keys[p*X_ACTIONS+X_KEY1+3]==SDL_SCANCODE_INTERNATIONAL1&&
              keys[p*X_ACTIONS+X_KEY1]==SDL_SCANCODE_LSHIFT&&keys[p*X_ACTIONS+X_ENTER]==SDL_SCANCODE_SPACE,
              p?"player 2's controls press the same keys":"Pinball Pinball: A and L1 the left flippers (Z), B and R1 the right ones (_), X the plunger, Start SPACE");
    for(a=0;a<2*X_ACTIONS;a++)kept+=keys[a]!=0;
    check(kept==12,"no other control of either player gets a key");
    check(!x_pad_key_defaults("Button C\tZ\nButton A\tNOKEY\n")&&!x_pad_key_defaults("")&&!x_pad_key_defaults("Button A Z\n"),
          "an unknown control, an unknown key or a line without its tab gives the joystick back");
    /* The key a control holds reaches the machine: the right flipper « _ » from the pad, nothing from the PC keyboard. */
    release_all();memset(ca.pad_key,0,sizeof ca.pad_key);input_focus=true;guest_keyboard=false;
    check(!guest_key(RETROK_UNDERSCORE),"« _ » is up while no control holds it");
    ca.pad_key[SDL_SCANCODE_INTERNATIONAL1]=1;
    check(guest_key(RETROK_UNDERSCORE)&&!guest_key(RETROK_SLASH),"a control holding « _ » presses the X68000's « _ » and nothing else");
    memset(ca.pad_key,0,sizeof ca.pad_key);
}
/* A multiplayer session (independent review of spec/refresh-letters, 7 December 2026): the keys travel as places, so a QWERTY
 * seat and an AZERTY seat that type the same text send the same bits, and every seat reads the same X68000 keys from them. */
static void sent_by(void(*layout)(void),const SDL_Scancode*down,unsigned count,uint8_t*bits){
    static Uint8 state[SDL_NUM_SCANCODES],places[SDL_NUM_SCANCODES];unsigned i;
    layout();memset(state,0,sizeof state);
    for(i=0;i<count;i++)state[down[i]]=1;
    key_places_of(state,places,fake_scan_of,fake_key_of);rrhk_keys_pack(places,bits);
}
/* The X68000's 320 keys as a seat with this layout reads them from the session's keys, through the frontend's own code with the
 * seat's layout in place: its session reader (session_key), or the old reading through the seat's layout (key_scan). */
static void seat_matrix(void(*layout)(void),const Uint8*session,Uint8*matrix,int by_layout){
    unsigned id,scan;layout();seat_layout_on=1;
    for(id=0;id<320;id++){
        scan=key_scan(id);
        matrix[id]=(Uint8)(by_layout?scan!=SDL_SCANCODE_UNKNOWN&&session[scan]!=0:session_key(id,session));
    }
    seat_layout_on=0;
}
static void session_layout_checks(void){
    /* « a », « m », « ; », « / », « 1 », Return, the space, the left arrow, the left Shift and the keypad's « - »: where each layout has them */
    static const SDL_Scancode us[]={SDL_SCANCODE_A,SDL_SCANCODE_M,SDL_SCANCODE_SEMICOLON,SDL_SCANCODE_SLASH,SDL_SCANCODE_1,SDL_SCANCODE_RETURN,
        SDL_SCANCODE_SPACE,SDL_SCANCODE_LEFT,SDL_SCANCODE_LSHIFT,SDL_SCANCODE_KP_MINUS};
    static const SDL_Scancode fr[]={SDL_SCANCODE_Q,SDL_SCANCODE_SEMICOLON,SDL_SCANCODE_COMMA,SDL_SCANCODE_SLASH,SDL_SCANCODE_1,SDL_SCANCODE_RETURN,
        SDL_SCANCODE_SPACE,SDL_SCANCODE_LEFT,SDL_SCANCODE_LSHIFT,SDL_SCANCODE_KP_MINUS};
    static const unsigned typed[]={RETROK_a,RETROK_m,RETROK_SEMICOLON,RETROK_SLASH,RETROK_1,RETROK_RETURN,RETROK_SPACE,RETROK_LEFT,RETROK_LSHIFT,RETROK_KP_MINUS};
    static Uint8 session[SDL_NUM_SCANCODES],seat_us[320],seat_fr[320],old_us[320],old_fr[320],all[SDL_NUM_SCANCODES],places[SDL_NUM_SCANCODES];
    uint8_t bits_us[RRHK_SESSION_KEY_BYTES],bits_fr[RRHK_SESSION_KEY_BYTES];unsigned i,down=0,right=1;
    sent_by(layout_us,us,sizeof us/sizeof us[0],bits_us);
    sent_by(layout_fr,fr,sizeof fr/sizeof fr[0],bits_fr);
    check(!memcmp(bits_us,bits_fr,sizeof bits_us),"session: a QWERTY seat and an AZERTY seat typing the same text send the same keys");
    rrhk_keys_unpack(bits_fr,session);
    /* the seat's layout reaches the frontend's code: on the AZERTY seat its own reading of « a » is the Q key */
    layout_us();seat_layout_on=1;right=key_scan(RETROK_a)==SDL_SCANCODE_A;
    layout_fr();right&=key_scan(RETROK_a)==SDL_SCANCODE_Q&&key_scan(RETROK_m)==SDL_SCANCODE_SEMICOLON;seat_layout_on=0;
    check(right,"session: the frontend reads a US seat's and an AZERTY seat's own layout (the harness's seat layout)");
    right=1;
    seat_matrix(layout_us,session,seat_us,0);seat_matrix(layout_fr,session,seat_fr,0);
    check(!memcmp(seat_us,seat_fr,sizeof seat_us),"session: a QWERTY seat and an AZERTY seat give the X68000 the same 320 keys");
    for(i=0;i<sizeof typed/sizeof typed[0];i++)right&=seat_us[typed[i]];
    for(i=0;i<320;i++)down+=seat_us[i];
    check(right&&down==sizeof typed/sizeof typed[0],"session: the X68000 gets « a m ; / 1 », Return, space, left, Shift and keypad « - », nothing else");
    seat_matrix(layout_us,session,old_us,1);seat_matrix(layout_fr,session,old_fr,1);
    check(memcmp(old_us,old_fr,sizeof old_us)!=0,"session: read through each seat's own layout the two seats would differ (the fault this fixes)");
    layout_us();
    for(i=1,right=1;i<320;i++)right&=key_place(i)==key_scan_by(i,fake_scan_of,fake_key_of);   /* id 0: the fake layout's empty places */
    check(right,"session: every seat reads the X68000's keys at the US places, its own layout aside");
    /* A US seat sends its keyboard unchanged: the places are the US layout's own keys. */
    layout_us();memset(all,0,sizeof all);
    for(i=4;i<=100;i++)all[i]=1;
    for(i=224;i<=231;i++)all[i]=1;
    key_places_of(all,places,fake_scan_of,fake_key_of);
    check(!memcmp(all,places,sizeof all),"session: a US seat's keys go as they are");
    layout_us();
}
int main(void){
    int first,second;SDL_Joystick*virtual_pad[2]={0};SDL_JoystickID ids[2];unsigned i;
    SDL_SetMainReady();SDL_setenv("SDL_VIDEODRIVER","dummy",1);SDL_setenv("SDL_AUDIODRIVER","dummy",1);
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS,"1");
    if(SDL_Init(SDL_INIT_VIDEO|SDL_INIT_GAMECONTROLLER|SDL_INIT_JOYSTICK|SDL_INIT_EVENTS)){fprintf(stderr,"SDL: %s\n",SDL_GetError());return 2;}
    SDL_Window *probe=SDL_CreateWindow("X68000 input test",0,0,64,64,SDL_WINDOW_HIDDEN);
    if(!probe){fprintf(stderr,"SDL window: %s\n",SDL_GetError());return 2;}
    /* The developer may have a real pad plugged in. Remove only its initial
     * enumeration events; this isolated test explicitly opens virtual pads. */
    SDL_FlushEvents(SDL_FIRSTEVENT,SDL_LASTEVENT);
    {wchar_t ini[4096];rr_executable_directory(ini,4000);rr_wide_append(ini,4096,RR_SLASH_W L"datas" RR_SLASH_W L"Retro-Recomp.ini");rr_remove(ini);}
    rrhk_bind(rrhk_adapter());rrhk_load_bindings();rrhk_options_init(L"X68000");rrhk_options_keyboard("X68000",10);
    ca.windowed=true;input_focus=true;release_all();
    check(rrhk_ui()->keys[0][X_A]==SDL_SCANCODE_S&&rrhk_ui()->keys[0][X_B]==SDL_SCANCODE_D,"unsaved defaults are S and D by position (1.7.6)");
    check(rrhk_ui()->buttons[0][X_PAUSE]==X_NO_PAD&&rrhk_ui()->keys[0][X_PAUSE]==SDL_SCANCODE_UNKNOWN&&X_ACTIONS==X_PAUSE+1+RRHK_KEY_ROWS,"no pause binding by default, no restart row, the six key rows last");
    first=SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,SDL_CONTROLLER_AXIS_MAX,SDL_CONTROLLER_BUTTON_MAX,0);
    check(first>=0,"SDL virtual first controller attached");if(first<0)return 2;
    virtual_pad[0]=SDL_JoystickOpen(first);ids[0]=SDL_JoystickInstanceID(virtual_pad[0]);
    rrhk_open_pads();next(); /* Startup scan + queued device-added. */
    check(instance(0)==ids[0]&&instance(1)==-1,"startup enumeration and added event do not duplicate a controller");
    second=SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,SDL_CONTROLLER_AXIS_MAX,SDL_CONTROLLER_BUTTON_MAX,0);
    check(second>=0,"SDL virtual second controller attached");if(second<0)return 2;
    virtual_pad[1]=SDL_JoystickOpen(second);ids[1]=SDL_JoystickInstanceID(virtual_pad[1]);next();
    check(instance(0)==ids[0]&&instance(1)==ids[1]&&ids[0]!=ids[1],"two controller ports have distinct physical identities, dealt in plug order");
    SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_A,1);
    SDL_JoystickSetVirtualButton(virtual_pad[1],SDL_CONTROLLER_BUTTON_B,1);SDL_JoystickUpdate();next();
    check(joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_A),"port one virtual A maps to first game button");
    check(joy(1,RETRO_DEVICE_ID_JOYPAD_A)&&!joy(1,RETRO_DEVICE_ID_JOYPAD_B),"port two virtual B maps to second game button independently");
    for(i=0;i<2;i++){
        SDL_JoystickSetVirtualButton(virtual_pad[i],SDL_CONTROLLER_BUTTON_LEFTSTICK,1);
        SDL_JoystickSetVirtualButton(virtual_pad[i],SDL_CONTROLLER_BUTTON_RIGHTSTICK,1);
        SDL_JoystickSetVirtualButton(virtual_pad[i],SDL_CONTROLLER_BUTTON_BACK,1);
        SDL_JoystickSetVirtualAxis(virtual_pad[i],SDL_CONTROLLER_AXIS_TRIGGERLEFT,32767);
        SDL_JoystickSetVirtualAxis(virtual_pad[i],SDL_CONTROLLER_AXIS_TRIGGERRIGHT,32767);
    }SDL_JoystickUpdate();next();
    for(i=0;i<2;i++)check(!joy(i,RETRO_DEVICE_ID_JOYPAD_L3)&&!joy(i,RETRO_DEVICE_ID_JOYPAD_R3)&&!joy(i,RETRO_DEVICE_ID_JOYPAD_SELECT)&&!joy(i,RETRO_DEVICE_ID_JOYPAD_L2)&&!joy(i,RETRO_DEVICE_ID_JOYPAD_R2),"stick clicks, Select and private menu triggers remain unassigned");
    SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_A,0);
    SDL_JoystickSetVirtualButton(virtual_pad[1],SDL_CONTROLLER_BUTTON_B,0);
    SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_LEFTSTICK,0);SDL_JoystickSetVirtualButton(virtual_pad[1],SDL_CONTROLLER_BUTTON_LEFTSTICK,0);
    SDL_JoystickSetVirtualAxis(virtual_pad[1],SDL_CONTROLLER_AXIS_LEFTX,20000);
    SDL_JoystickSetVirtualAxis(virtual_pad[1],SDL_CONTROLLER_AXIS_LEFTY,-20000);SDL_JoystickUpdate();next();
    check(joy(1,RETRO_DEVICE_ID_JOYPAD_RIGHT)&&joy(1,RETRO_DEVICE_ID_JOYPAD_UP)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_RIGHT),"independent directional axes use the selected controller port");
    SDL_JoystickSetVirtualAxis(virtual_pad[1],SDL_CONTROLLER_AXIS_LEFTX,15000);SDL_JoystickUpdate();next();
    check(!joy(1,RETRO_DEVICE_ID_JOYPAD_RIGHT),"the stick dead zone is the common 16000, not the former 12000");
    SDL_JoystickSetVirtualAxis(virtual_pad[1],SDL_CONTROLLER_AXIS_LEFTX,0);SDL_JoystickSetVirtualAxis(virtual_pad[1],SDL_CONTROLLER_AXIS_LEFTY,0);SDL_JoystickUpdate();
    held()[SDL_SCANCODE_LEFT]=held()[SDL_SCANCODE_RIGHT]=1;next();
    check(!joy(0,RETRO_DEVICE_ID_JOYPAD_LEFT)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_RIGHT),"opposite directions cancel, as on every console");
    release_all();held()[SDL_SCANCODE_S]=1;next();
    check(joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&!joy(1,RETRO_DEVICE_ID_JOYPAD_B),"keyboard S (button A since 1.7.6) only affects port one");
    check(key_scan(RETROK_z)==(unsigned)SDL_GetScancodeFromKey(SDLK_z),"guest keyboard Z follows SDL logical layout rather than US physical position");
    held()[SDL_GetScancodeFromKey(SDLK_w)]=1;
    check(guest_key(RETROK_w)==1&&guest_key(RETROK_z)==0,"logical W and Z stay distinct for guest keyboard");
    /* F1-F10 are the computer's (R26, Arthur 6 December 2026); under Ctrl, F8 and F9 are the kit's save and load. */
    release_all();held()[SDL_SCANCODE_F8]=held()[SDL_SCANCODE_F9]=1;guest_keyboard=false;key_event(SDLK_F8,KMOD_NONE);key_event(SDLK_F9,KMOD_NONE);
    check(guest_key(RETROK_F8)&&guest_key(RETROK_F9),"F8 and F9 reach the guest by default");
    SDL_SetModState(KMOD_LCTRL);
    check(!guest_key(RETROK_F8)&&!guest_key(RETROK_F9),"Ctrl+F8 and Ctrl+F9 are the host's save/load");
    SDL_SetModState(KMOD_NONE);
    /* D55 (7 December 2026, Pinball Pinball): the bare M is the X68000's; Ctrl+M is the kit's Mute, and neither the M nor that Ctrl
     * reaches the X68000, even with Ctrl let go first; once M is let go and pressed again it is the X68000's */
    release_all();held()[SDL_SCANCODE_M]=1;
    check(guest_key(RETROK_m)==1,"the bare M reaches the X68000");
    release_all();held()[SDL_SCANCODE_LCTRL]=1;SDL_SetModState(KMOD_LCTRL);key_event(SDLK_m,KMOD_LCTRL);held()[SDL_SCANCODE_M]=1;
    check(!guest_key(RETROK_m)&&!guest_key(RETROK_LCTRL),"Ctrl+M reaches neither the X68000's M nor its Ctrl");
    held()[SDL_SCANCODE_LCTRL]=0;SDL_SetModState(KMOD_NONE);
    check(!guest_key(RETROK_m),"Ctrl let go first: M stays the kit's until let go");
    {SDL_Event up;memset(&up,0,sizeof up);up.type=SDL_KEYUP;up.key.keysym.scancode=SDL_SCANCODE_M;up.key.keysym.sym=SDLK_m;SDL_PushEvent(&up);}
    held()[SDL_SCANCODE_M]=0;next();held()[SDL_SCANCODE_M]=1;
    check(guest_key(RETROK_m)==1,"M let go and pressed again is the X68000's");
    release_all();held()[SDL_SCANCODE_F8]=held()[SDL_SCANCODE_F9]=1;      /* as the checks below expect them */
    held()[SDL_SCANCODE_ESCAPE]=1;
    check(!guest_key(RETROK_ESCAPE),"frontend Escape cannot pause a game after a menu closes");
    key_event(SDLK_k,(SDL_Keymod)(KMOD_CTRL|KMOD_ALT));
    check(guest_keyboard&&guest_key(RETROK_F8)&&guest_key(RETROK_F9),"full guest keyboard toggle forwards F8/F9");
    check(guest_key(RETROK_ESCAPE),"full computer typing still includes guest Escape");
    held()[SDL_SCANCODE_F12]=1;
    check(!guest_key(RETROK_F12),"upstream F12 private menu never reaches guest");
    {SDL_Event typed;memset(&typed,0,sizeof(typed));typed.type=SDL_KEYDOWN;typed.key.keysym.scancode=SDL_SCANCODE_ESCAPE;typed.key.keysym.sym=SDLK_ESCAPE;
     check(rrhk_adapter()->event(&typed,&harness_running)&&harness_running,"in full typing a key press belongs to the guest and cannot quit");
     typed.key.keysym.scancode=SDL_SCANCODE_F2;typed.key.keysym.sym=SDLK_F2;
     check(rrhk_adapter()->event(&typed,&harness_running),"in full typing F2 belongs to the guest");
     typed.key.keysym.scancode=SDL_SCANCODE_F1;typed.key.keysym.sym=SDLK_F1;
     check(rrhk_adapter()->event(&typed,&harness_running),"in full typing F1 belongs to the guest too");
     typed.key.keysym.mod=KMOD_LCTRL;
     check(!rrhk_adapter()->event(&typed,&harness_running),"in full typing Ctrl+F1 still reaches the kit's help");}
    key_event(SDLK_k,(SDL_Keymod)(KMOD_CTRL|KMOD_ALT));
    check(!guest_keyboard,"the same chord returns to game shortcuts");
    release_all();
    /* Autofire: the common rule (decision D4, 28 October 2026): each new press starts on, per button, guest frames. */
    held()[SDL_SCANCODE_S]=1;rrhk_ui()->autofire=1;input_frame=0;
    ca.pad[0]=rrhk_pad_word(0,input_frame);check(joy(0,RETRO_DEVICE_ID_JOYPAD_B),"autofire: a new press starts on");
    input_frame=1;ca.pad[0]=rrhk_pad_word(0,input_frame);check(!joy(0,RETRO_DEVICE_ID_JOYPAD_B),"autofire: the next guest frame releases");
    input_frame=2;ca.pad[0]=rrhk_pad_word(0,input_frame);check(joy(0,RETRO_DEVICE_ID_JOYPAD_B),"autofire: one pulse per two guest frames");
    input_frame=3;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(!joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&!guest_key(RETROK_s),"the key bound to the button is the button: both release on the same guest frame");
    input_frame=4;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&guest_key(RETROK_s),"keyboard and joystick share the autofire press phase");
    held()[SDL_SCANCODE_D]=1;input_frame=5;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(joy(0,RETRO_DEVICE_ID_JOYPAD_A)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_B),"autofire is per button: a second button pressed later starts on its own");
    release_all();input_frame=7;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(!joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_A),"released buttons stay released");
    rrhk_ui()->keys[0][X_A]=SDL_SCANCODE_Q;held()[SDL_SCANCODE_Q]=1;input_frame=1;rrhk_autofire_reset();ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&guest_key(RETROK_q),"a rebound fire key starts on at its own press, whatever the frame parity");
    input_frame=2;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(!joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&!guest_key(RETROK_q),"rebound fire key also releases both input paths");
    guest_keyboard=true;
    check(guest_key(RETROK_q),"full computer typing is never pulsed");
    guest_keyboard=false;rrhk_ui()->keys[0][X_A]=SDL_GetScancodeFromKey(SDLK_w);release_all();rrhk_ui()->autofire=0;rrhk_autofire_reset();
    /* F5 held accelerates presentation. */
    held()[SDL_SCANCODE_F5]=1;
    check(!x_fast_forward()&&guest_key(RETROK_F5),"F5 alone is the guest's");
    SDL_SetModState(KMOD_LCTRL);
    check(x_fast_forward()&&!guest_key(RETROK_F5),"holding Ctrl+F5 accelerates presentation without changing guest controls");
    SDL_SetModState(KMOD_NONE);
    guest_keyboard=true;check(!x_fast_forward(),"full computer keyboard keeps F5 for the guest");
    guest_keyboard=false;SDL_SetModState(KMOD_LCTRL);rrhk_ui()->menu=1;check(!x_fast_forward(),"menus suppress fast loading");rrhk_ui()->menu=0;SDL_SetModState(KMOD_NONE);
    held()[SDL_SCANCODE_F5]=0;
    loading_holdoff=0;RRLoading loading={0};
    check(!rr_loading_update(&loading,1,123)&&!rr_loading_update(&loading,1,123),"one active transfer does not accelerate a changing scene");
    automatic_loading=rr_loading_update(&loading,1,123)!=0;
    check(automatic_loading&&!x_fast_forward(),"waiting image and disk activity never accelerate playback automatically");
    automatic_loading=rr_loading_update(&loading,0,123)!=0;
    check(!automatic_loading&&!x_fast_forward(),"disk inactivity restores normal speed without user intervention");
    automatic_loading=rr_loading_update(&loading,1,456)!=0;
    check(!automatic_loading,"a changing gameplay image suppresses automatic acceleration");
    automatic_loading=false;
    /* Mouse games: the buttons are the first two buttons, the directions and the stick move the pointer. */
    mouse_game=true;input_frame=1;release_all();rrhk_ui()->autofire=1;rrhk_autofire_reset();
    held()[SDL_GetScancodeFromKey(SDLK_w)]=1;input_frame=0;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_LEFT),"mouse-controlled game accepts the bound fire key as the left button");
    input_frame=1;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(!input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_LEFT),"mouse-controlled first button shares the autofire release phase");
    rrhk_ui()->autofire=0;release_all();held()[SDL_SCANCODE_RIGHT]=1;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_X)>0,"mouse-controlled game accepts keyboard directions");
    release_all();held()[SDL_SCANCODE_LEFT]=1;ca.pad[0]=rrhk_pad_word(0,input_frame);
    check(input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_X)<0,"left mouse emulation preserves signed movement");
    /* What this PC sends of it in a match (rrc_held): the kit's own answer with the controls on the keyboard, the pad alone otherwise. */
    held()[SDL_SCANCODE_LEFT]=1;
    check(rrc_held(RRC_LEFT)&&rrhk_action_held(0,RRC_LEFT)&&!rrc_held(RRC_RIGHT)&&!rrhk_action_held(0,RRC_RIGHT),"a match's mouse: the bound keys are the controls");
    guest_keyboard=true;ca.pad[0]=rrhk_local_pad_word(0,input_frame);
    check(!rrc_held(RRC_LEFT)&&!input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_X),"with the whole keyboard given to the computer its keys move no mouse, alone or for a match");
    guest_keyboard=false;
    mouse_game=false;release_all();ca.pad[0]=0;
    /* The mouse is captured by a click on an unknown computer game, never from a menu. */
    rrhk_ui()->menu=1;mouse_grab=false;
    SDL_Event click;SDL_zero(click);click.type=SDL_MOUSEBUTTONDOWN;click.button.button=SDL_BUTTON_LEFT;
    SDL_PushEvent(&click);next();
    check(!mouse_grab,"a frontend menu never captures the pointer");
    rrhk_ui()->menu=0;SDL_PushEvent(&click);next();
    check(mouse_grab,"clicking an unknown computer game captures its mouse without a hidden shortcut");
    /* A press of the middle button (the wheel) releases the captured mouse, and only that. */
    SDL_Event middle;SDL_zero(middle);middle.type=SDL_MOUSEBUTTONDOWN;middle.button.button=SDL_BUTTON_MIDDLE;
    SDL_PushEvent(&middle);next();
    check(!mouse_grab,"a middle click releases the captured mouse");
    SDL_PushEvent(&middle);next();
    check(!mouse_grab,"a middle click never captures the mouse");
    mouse_grab=false;SDL_SetRelativeMouseMode(SDL_FALSE);
    release_all();held()[SDL_SCANCODE_H]=held()[SDL_SCANCODE_P]=1;
    check(guest_key(RETROK_h)&&guest_key(RETROK_p),"H and P reach the guest in ordinary shortcut mode");
    guest_keyboard=true;held()[SDL_SCANCODE_F1]=held()[SDL_SCANCODE_F11]=1;
    check(guest_key(RETROK_F1)&&!guest_key(RETROK_F11),"in full typing F1 reaches the guest and the pause key F11 cannot leak");
    SDL_SetModState(KMOD_LCTRL);
    check(!guest_key(RETROK_F1),"Ctrl+F1 stays with Retro-Recomp and cannot leak into the guest");
    SDL_SetModState(KMOD_NONE);
    guest_keyboard=false;
    release_all();held()[SDL_SCANCODE_S]=1;
    SDL_SetModState((SDL_Keymod)(KMOD_CTRL|KMOD_ALT));held()[SDL_SCANCODE_UP]=1;held()[SDL_GetScancodeFromKey(SDLK_h)]=1;next();
    check(!guest_key(RETROK_h)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_B)&&!joy(0,RETRO_DEVICE_ID_JOYPAD_UP),"Ctrl Alt shortcuts are not forwarded as guest keyboard or keyboard joystick input");
    SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_START,1);SDL_JoystickUpdate();next();
    check(guest_key(RETROK_RETURN),"controller Start remains independent from keyboard shortcuts");
    SDL_SetModState(KMOD_NONE);SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_START,0);SDL_JoystickUpdate();release_all();
    mouse_grab=true;mouse_dx=12;mouse_dy=-8;mouse_buttons=SDL_BUTTON_LMASK;
    SDL_JoystickSetVirtualButton(virtual_pad[1],SDL_CONTROLLER_BUTTON_DPAD_RIGHT,1);SDL_JoystickUpdate();
    focus_event(SDL_WINDOWEVENT_FOCUS_LOST);
    check(!input_focus&&!input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_X)&&!input_state(0,RETRO_DEVICE_MOUSE,0,RETRO_DEVICE_ID_MOUSE_LEFT)&&!joy(1,RETRO_DEVICE_ID_JOYPAD_RIGHT),"focus loss clears mouse input and suppresses physical gamepads");
    focus_event(SDL_WINDOWEVENT_FOCUS_GAINED);check(input_focus&&joy(1,RETRO_DEVICE_ID_JOYPAD_RIGHT),"SDL focus event restores input focus");
    SDL_JoystickSetVirtualButton(virtual_pad[1],SDL_CONTROLLER_BUTTON_DPAD_RIGHT,0);SDL_JoystickUpdate();
    mouse_grab=false;SDL_GetRelativeMouseState(NULL,NULL);next();
    check(!mouse_dx&&!mouse_dy&&!mouse_buttons,"uncaptured mouse motion and buttons are not forwarded");
    check(!joy(2,RETRO_DEVICE_ID_JOYPAD_MASK),"unconfigured third controller port cannot leak inputs");
    /* D48: every key of the pad's table, held by a control, is the machine's: exactly the one libretro key it stands for, and neither the joystick nor the
     * Return of a Start that holds another key. A key typed on the PC keyboard where the control is bound stays the control's. */
    {
        const RrhkMachine*m=rrhk_adapter();int k,seen=0,wrong=0,joystick=0;unsigned id,which=0,first_id=0;static unsigned char taken[512];
        snprintf(player_config,sizeof player_config,"pad-keys-harness.cfg");
        for(k=0;k<m->guest_key_count;k++){
            FILE*f;unsigned held_ids=0;
            if(!m->guest_keys[k].label)continue;
            f=fopen("pad-keys.cfg","wb");fprintf(f,"Retro-Recomp pad keys 1\np1_%d=%d\n",X_LEFT,m->guest_keys[k].scan);fclose(f);
            rrhk_pad_keys_load();rrc_pads(X_BIT(X_LEFT),0);
            for(id=1;id<320;id++)if(guest_key(id)){held_ids++;which=id;}
            /* RSHIFT and RCTRL are no key of the table; a key is one libretro key, never one another already is. */
            if(held_ids!=1||which>=512||taken[which]){wrong++;fprintf(stderr,"key %s: %u libretro keys, the last %u\n",m->guest_keys[k].label,held_ids,which);}
            else taken[which]=1;
            joystick|=joy(0,RETRO_DEVICE_ID_JOYPAD_LEFT);seen++;if(!first_id)first_id=which;
        }
        check(seen>70&&!wrong,"every key of the pad's table is one libretro key of its own");
        check(!joystick,"a control that holds a key is no joystick direction");
        {FILE*f=fopen("pad-keys.cfg","wb");fprintf(f,"Retro-Recomp pad keys 1\np1_%d=%d\n",X_ENTER,SDL_SCANCODE_SPACE);fclose(f);}
        rrhk_pad_keys_load();SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_START,1);SDL_JoystickUpdate();next();
        check(guest_key(RETROK_SPACE)&&!guest_key(RETROK_RETURN),"Start with a key presses that key alone");
        rrhk_ui()->menu=RRHK_MENU_OPTIONS;check(!guest_key(RETROK_SPACE),"no key of the pad in a menu");rrhk_ui()->menu=0;
        SDL_JoystickSetVirtualButton(virtual_pad[0],SDL_CONTROLLER_BUTTON_START,0);SDL_JoystickUpdate();
        remove("pad-keys.cfg");rrhk_pad_keys_load();next();
        check(!guest_key(RETROK_SPACE)&&!rrhk_pad_key(0,X_ENTER),"no file, no key");
    }
    /* Actual removal is processed with the kit's hot-plug, while the host still owns its gamecontroller handle. */
    check(SDL_JoystickDetachVirtual(second)==0,"SDL virtual second device detached while host handle is open");next();
    check(instance(0)==ids[0]&&instance(1)==-1,"device-removed event releases only the corresponding controller slot");
    SDL_JoystickClose(virtual_pad[1]);virtual_pad[1]=NULL;
    rrhk_open_pads();rrhk_open_pads();
    check(instance(0)==ids[0]&&instance(1)==-1,"repeated hotplug enumeration does not duplicate the surviving controller");
    second=SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,SDL_CONTROLLER_AXIS_MAX,SDL_CONTROLLER_BUTTON_MAX,0);
    virtual_pad[1]=SDL_JoystickOpen(second);ids[1]=SDL_JoystickInstanceID(virtual_pad[1]);next();
    check(instance(0)==ids[0]&&instance(1)==ids[1]&&ids[0]!=ids[1],"new device-added event fills the free second port without reopening the first");
    rrhk_close_pads();
    SDL_JoystickClose(virtual_pad[1]);SDL_JoystickDetachVirtual(second);
    SDL_JoystickClose(virtual_pad[0]);SDL_JoystickDetachVirtual(first);
    sign_place_checks();pinball_pad_key_checks();session_layout_checks();
    SDL_DestroyWindow(probe);SDL_Quit();
    printf("{\"suite\":\"SDL virtual controller and frontend callbacks\",\"checks\":%u,\"failures\":%u,\"keyboard_boundary_injection\":true}\n",checks,failures);
    return failures?1:0;
}
