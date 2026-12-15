/* Original Retro-Recomp, MIT. The X68000's own part of the player menus on the host kit: the computer's events
 * (guest keyboard, Ctrl+Alt chords, function keys, pause, help pages) and real software-rendered pages. The kit's
 * pages themselves are proved by the A/B battery (tools/hostkit_ab.py) and the self-tests of the shell. */
#include <SDL.h>
#define main rr_unused_frontend_main
#include "../native/x68000_reference/reference_host.c"
/* The kit functions the harness drives directly (clang refuses implicit declarations). */
#include "hostkit/hostkit_internal.h"
#undef main
static unsigned checks,failures;
static bool harness_running=true;
static void check(int okay,const char *name){checks++;if(!okay){failures++;fprintf(stderr,"FAIL: %s\n",name);}}
static bool press(SDL_Scancode scan,SDL_Keymod mod){
    SDL_Event e;memset(&e,0,sizeof(e));e.type=SDL_KEYDOWN;e.key.keysym.scancode=scan;e.key.keysym.sym=SDL_GetKeyFromScancode(scan);e.key.keysym.mod=mod;
    return rrhk_adapter()->event(&e,&harness_running);
}
static void lift(SDL_Scancode scan){
    SDL_Event e;memset(&e,0,sizeof(e));e.type=SDL_KEYUP;e.key.keysym.scancode=scan;e.key.keysym.sym=SDL_GetKeyFromScancode(scan);
    rrhk_adapter()->event(&e,&harness_running);
}
#define CHORD (SDL_Keymod)(KMOD_CTRL|KMOD_ALT)
int main(int argc,char **argv){
    int verify=argc>1&&!strcmp(argv[1],"--verify");wchar_t path[4096];RrhkUi *ui;
    SDL_SetMainReady();SDL_setenv("SDL_VIDEODRIVER","dummy",1);SDL_setenv("SDL_AUDIODRIVER","dummy",1);
    if(SDL_Init(SDL_INIT_VIDEO|SDL_INIT_AUDIO|SDL_INIT_EVENTS|SDL_INIT_GAMECONTROLLER))return 2;
    SDL_Window *window=SDL_CreateWindow("X68000 menus",0,0,768,576,SDL_WINDOW_HIDDEN);
    SDL_Renderer *renderer=SDL_CreateRenderer(window,-1,SDL_RENDERER_SOFTWARE);if(!renderer)return 2;
    SDL_FlushEvents(SDL_FIRSTEVENT,SDL_LASTEVENT);
    rr_executable_directory(path,4000);rr_wide_append(path,4096,RR_SLASH_W L"datas" RR_SLASH_W L"Retro-Recomp.ini");
    if(!verify)rr_remove(path);
    rrhk_bind(rrhk_adapter());rrhk_load_bindings();rrhk_options_init(L"X68000");rrhk_options_keyboard("X68000",10);
    ui=rrhk_ui();ca.windowed=true;
    check(rr_menu_init(renderer),"shared font atlas initializes");
    if(verify){
        check(ui->filter==3,"scanlines persist across a fresh process");
        check(ui->fullscreen==1,"pixel display mode persists across a fresh process");
        check(ui->language==1&&rr_language_get()==1,"language persists across a fresh process");
        check(ui->buttons[0][X_PAUSE]==SDL_CONTROLLER_BUTTON_LEFTSTICK,"explicit L3 assignment persists");
        check(ui->keys[0][X_A]==SDL_GetScancodeFromKey(SDLK_z),"explicit fire binding overrides the new W default after restart");
        check(!guest_keyboard&&ui->autofire,"autofire persists across a fresh process; the keyboard starts with the game controls (its owner is per game)");
        {FILE *f;snprintf(player_config,sizeof(player_config),"%s","menu-player.cfg");f=fopen(player_config,"wb");
         if(f){fputs("fullscreen=0 keyboard=1 autofire=0 width=768 height=576\n",f);fclose(f);}
         player_load(NULL);check(guest_keyboard,"the game's own player.cfg gives the keyboard back to the computer");remove(player_config);}
    }else{
        /* Pause: F11, or the Pause binding of a player. */
        check(press(SDL_SCANCODE_F11,KMOD_NONE)&&ui->paused,"F11 pauses without consuming a letter key");
        check(player_blocked(),"a paused guest is blocked");
        press(SDL_SCANCODE_F11,KMOD_NONE);check(!player_blocked(),"F11 resumes without consuming a letter key");
        check(!press(SDL_SCANCODE_H,KMOD_NONE)&&!press(SDL_SCANCODE_P,KMOD_NONE)&&!player_blocked(),"H and P remain available to computer games instead of opening help or pause");
        ui->keys[0][X_PAUSE]=SDL_SCANCODE_P;
        check(press(SDL_SCANCODE_P,KMOD_NONE)&&ui->paused,"the Pause binding pauses");
        press(SDL_SCANCODE_P,KMOD_NONE);check(!ui->paused,"the Pause binding resumes");
        ui->menu=1;press(SDL_SCANCODE_P,KMOD_NONE);check(!ui->paused,"a menu ignores the Pause binding");ui->menu=0;
        guest_keyboard=true;check(press(SDL_SCANCODE_P,KMOD_NONE)&&!ui->paused,"full typing leaves P to the guest");guest_keyboard=false;
        ui->keys[0][X_PAUSE]=SDL_SCANCODE_UNKNOWN;
        /* Escape closes a menu entirely before it can do anything else. */
        ui->menu=1;
        check(!press(SDL_SCANCODE_ESCAPE,KMOD_NONE)&&ca.escape_held,"menu Escape starts as the frontend's");
        ui->menu=0;
        check(press(SDL_SCANCODE_ESCAPE,KMOD_NONE),"menu Escape is consumed until release");
        {SDL_Event again;memset(&again,0,sizeof(again));again.type=SDL_KEYDOWN;again.key.repeat=1;again.key.keysym.scancode=SDL_SCANCODE_ESCAPE;
         check(rrhk_adapter()->event(&again,&harness_running)&&harness_running,"held menu Escape cannot become a quit event");}
        static Uint8 *state;state=(Uint8*)SDL_GetKeyboardState(NULL);keys=state;state[SDL_SCANCODE_ESCAPE]=1;guest_keyboard=true;
        check(!input_state(0,RETRO_DEVICE_KEYBOARD,0,RETROK_ESCAPE),"menu Escape never leaks into the full guest keyboard");
        lift(SDL_SCANCODE_ESCAPE);
        check(!ca.escape_held&&input_state(0,RETRO_DEVICE_KEYBOARD,0,RETROK_ESCAPE),"release restores ordinary guest Escape handling");
        guest_keyboard=false;state[SDL_SCANCODE_ESCAPE]=0;
        /* Help: one page, the computer's chords in its section (D66); Tab there turns the menu's pages, outside it is the guest's. */
        {   static RrhkHelpRow rows[128];int chords=0,plain=0,n;
            ui->menu=RRHK_MENU_HELP;rrhk_menu_draw(renderer);n=rrhk_help_list(rows,128);
            for(int i=0;i<n;i++){chords+=rows[i].section==RRHK_HELP_MACHINE&&!strncmp(rows[i].cap,"Ctrl+Alt+",9);plain+=rows[i].section==0&&!strcmp(rows[i].cap,"Ctrl+F1");}
            check(chords==10&&plain==1,"the help lists the ten chords of the computer, and F1 under Ctrl");
            check(!press(SDL_SCANCODE_TAB,KMOD_NONE)&&ui->menu==RRHK_MENU_HELP,"Tab on the page is left to the kit");ui->menu=0;}
        /* Ctrl+Alt chords belong to the computer and always win. */
        check(press(SDL_SCANCODE_H,CHORD)&&ui->menu==RRHK_MENU_HELP,"Ctrl+Alt+H opens help");
        press(SDL_SCANCODE_H,CHORD);check(!ui->menu,"Ctrl+Alt+H closes it");
        press(SDL_SCANCODE_O,CHORD);check(ui->menu==RRHK_MENU_OPTIONS,"Ctrl+Alt+O opens the options");ui->menu=0;
        press(SDL_SCANCODE_K,CHORD);check(guest_keyboard,"Ctrl+Alt+K hands the keyboard to the guest");
        press(SDL_SCANCODE_H,CHORD);check(ui->menu==RRHK_MENU_HELP,"explicit computer chord regains host help in full typing");ui->menu=0;
        press(SDL_SCANCODE_K,CHORD);check(!guest_keyboard,"Ctrl+Alt+K returns to game shortcuts");
        /* The F2 options row (1.6.9) is the same switch; only its pseudo-key reaches it, never a real key. */
        check(rrhk_adapter()->key_event(ui,(SDL_Scancode)RRC_ROW_KEYBOARD,&harness_running)&&guest_keyboard,"the F2 row hands the keyboard to the computer");
        check(rrhk_adapter()->key_event(ui,(SDL_Scancode)RRC_ROW_KEYBOARD,&harness_running)&&!guest_keyboard,"the F2 row gives it back to the game controls");
        check(!rrhk_adapter()->key_event(ui,SDL_SCANCODE_K,&harness_running)&&!guest_keyboard,"a real K is never the row");
        press(SDL_SCANCODE_F,CHORD);check(ui->autofire,"Ctrl+Alt+F is the kit's autofire");press(SDL_SCANCODE_F,CHORD);check(!ui->autofire,"and turns it off again");
        check(harness_running,"nothing quit so far");press(SDL_SCANCODE_Q,CHORD);check(!harness_running,"Ctrl+Alt+Q quits");harness_running=true;
        press(SDL_SCANCODE_PAGEDOWN,CHORD);check(want_swap&&swap_direction==1&&!swap_drive,"Ctrl+Alt+Page Down is the next disk of FDD0");want_swap=false;
        press(SDL_SCANCODE_PAGEUP,(SDL_Keymod)(CHORD|KMOD_SHIFT));check(want_swap&&swap_direction==-1&&swap_drive==1,"Shift selects FDD1");want_swap=false;
        press(SDL_SCANCODE_BACKSPACE,CHORD);check(want_eject,"Ctrl+Alt+Backspace ejects");want_eject=false;
        /* Function keys (R26, Arthur 6 December 2026): F1-F10 are the X68000's by default and every Retro-Recomp shortcut is under Ctrl; the
         * options row gives them back to Retro-Recomp, and a player's own "fkeys_machine=0" keeps them there. */
        check(press(SDL_SCANCODE_F2,KMOD_NONE)&&press(SDL_SCANCODE_F8,KMOD_NONE)&&press(SDL_SCANCODE_F1,KMOD_NONE)&&press(SDL_SCANCODE_F10,KMOD_NONE),"F1 to F10 go to the X68000 by default");
        check(!ui->menu&&!ui->paused,"and open nothing");
        check(!press(SDL_SCANCODE_F2,KMOD_LCTRL)&&!press(SDL_SCANCODE_F8,KMOD_LCTRL)&&!press(SDL_SCANCODE_F1,KMOD_LCTRL),"Ctrl+F1, Ctrl+F2 and Ctrl+F8 stay Retro-Recomp's");
        {   /* the words that name the keys (the review's S4): the options rows, the notices and the help say Ctrl+ while the computer has F1-F10 */
            char text[160];
            check(!strcmp(rrhk_ctrl_keys("F6 Autofire: ON",text,sizeof text),"Ctrl+F6 Autofire: ON"),"an options row names Ctrl+F6");
            check(!strcmp(rrhk_ctrl_keys("F12 Record fallback hints: ON",text,sizeof text),"Ctrl+F12 Record fallback hints: ON"),"the fallback hints are Ctrl+F12");
            check(!strcmp(rrhk_ctrl_keys("F1  Help | Shift+F1 Restart",text,sizeof text),"Ctrl+F1  Help | Ctrl+Shift+F1 Restart"),"the restart is Ctrl+Shift+F1");
            check(RRHK_HELP_CAP_MAX==16,"a row's cap holds the longest key, 16 characters (Ctrl+Umschalt+F1)");
            rr_language_set(4);ui->language=4;ui->menu=RRHK_MENU_HELP;rrhk_menu_draw(renderer);ui->menu=0;rr_language_set(0);ui->language=0;     /* draws that 16-character cap */
            check(!strcmp(rrhk_ctrl_keys("F8  Save game state | F9  Load game state",text,sizeof text),"Ctrl+F8/F9  Save game state | Load game state"),"two following keys share one cap");
            check(!strcmp(rrhk_ctrl_keys("F7  Next language | F10  Screenshot",text,sizeof text),"Ctrl+F7  Next language | Ctrl+F10  Screenshot"),"keys that do not follow each other keep their own");
            check(!strcmp(rrhk_ctrl_keys("F11 Pause",text,sizeof text),"F11 Pause")&&!strcmp(rrhk_ctrl_keys("F1-F10 keys: X68000",text,sizeof text),"F1-F10 keys: X68000"),"F11 and the row's own name stay");
            check(!strcmp(rrhk_ctrl_keys("Ctrl+F2 menu",text,sizeof text),"Ctrl+F2 menu"),"a key already under Ctrl is not doubled");
        }
        check(rrhk_fkeys_guest()&&!press(SDL_SCANCODE_F12,KMOD_NONE),"F12 passes on to the kit, which opens the menu with it (the kit's loop is proved in hostkit_padkeys_selftest)");
        check(!press(SDL_SCANCODE_F12,KMOD_LCTRL),"Ctrl+F12 stays the kit's");
        check(press(SDL_SCANCODE_F11,KMOD_NONE)&&ui->paused,"F11 still pauses");ui->paused=0;
        ui->menu=2;check(!press(SDL_SCANCODE_F2,KMOD_NONE),"inside a menu F2 closes it without Ctrl");ui->menu=0;
        {wchar_t off[2]=L"0";rr_ini_set(L"X68000.Options",L"fkeys_machine",off,ui->ini_file);}
        rrhk_options_keyboard("X68000",10);
        check(!press(SDL_SCANCODE_F2,KMOD_NONE)&&!press(SDL_SCANCODE_F8,KMOD_NONE),"with the row on Retro-Recomp, the function keys are Retro-Recomp's again");
        check(!rrhk_fkeys_guest(),"and F12 is no longer the menu's second key");
        {   char text[160];
            check(!strcmp(rrhk_ctrl_keys("F6 Autofire: ON",text,sizeof text),"F6 Autofire: ON"),"with the row on Retro-Recomp the rows keep the plain keys");
            guest_keyboard=true;       /* full typing: F1-F10 are the guest's whatever the row says, and the keys are named under Ctrl */
            check(rrhk_fkeys_guest()&&!strcmp(rrhk_ctrl_keys("F8 Save",text,sizeof text),"Ctrl+F8 Save"),"full typing names Ctrl+F8 too");
            guest_keyboard=false;
        }
        {wchar_t on[2]=L"1";rr_ini_set(L"X68000.Options",L"fkeys_machine",on,ui->ini_file);}
        rrhk_options_keyboard("X68000",10);
        /* Every shared page renders in every game language, on the real renderer. */
        for(int lang=0;lang<RR_LANGUAGE_COUNT;lang++){
            rr_language_set(lang);ui->language=lang;
            ui->menu=RRHK_MENU_HELP;SDL_RenderClear(renderer);rrhk_menu_draw(renderer);
            {   /* the first help page in each game language, saved for the check of the Ctrl+ lines (R26 review, S5) */
                int w,h;SDL_GetRendererOutputSize(renderer,&w,&h);
                SDL_Surface *shot=SDL_CreateRGBSurfaceWithFormat(0,w,h,32,SDL_PIXELFORMAT_ARGB8888);
                char *base=SDL_GetBasePath(),name[4096];snprintf(name,sizeof(name),"%smenu-help-%d.bmp",base?base:"",lang);
                check(shot&&SDL_RenderReadPixels(renderer,NULL,shot->format->format,shot->pixels,shot->pitch)==0&&SDL_SaveBMP(shot,name)==0,"the help page captured in each game language");
                if(shot)SDL_FreeSurface(shot);SDL_free(base);
            }
            check(!rrhk_help_overflow(NULL,0),"every text of the help fits in each game language");
            ui->menu=RRHK_MENU_CONTROLS;rrhk_menu_draw(renderer);
            ui->menu=RRHK_MENU_OPTIONS;rrhk_menu_draw(renderer);
            ui->menu=0;ui->paused=1;rrhk_menu_draw(renderer);ui->paused=0;
        }
        check(!core_error,"all menu pages render in every game language");
        rr_language_set(0);ui->language=0;ui->menu=RRHK_MENU_HELP;
        SDL_SetRenderDrawColor(renderer,0,0,0,255);SDL_RenderClear(renderer);rrhk_menu_draw(renderer);
        {   /* the first help page, with the keys under Ctrl (R26): the same pixels a game shows, for the capture of the sheet */
            int w,h;SDL_GetRendererOutputSize(renderer,&w,&h);
            SDL_Surface *first=SDL_CreateRGBSurfaceWithFormat(0,w,h,32,SDL_PIXELFORMAT_ARGB8888);
            char *base=SDL_GetBasePath(),name[4096];snprintf(name,sizeof(name),"%smenu-preview-first.bmp",base?base:"");
            check(first&&SDL_RenderReadPixels(renderer,NULL,first->format->format,first->pixels,first->pitch)==0&&SDL_SaveBMP(first,name)==0,"the first help page captured from the actual SDL renderer");
            if(first)SDL_FreeSurface(first);SDL_free(base);
        }
        {   /* the options page, whose rows name Ctrl+F3, Ctrl+F4, Ctrl+F6, Ctrl+F7 while the computer has F1-F10 (R26 review, S4) */
            int w,h;ui->menu=RRHK_MENU_OPTIONS;ui->row=0;
            SDL_SetRenderDrawColor(renderer,0,0,0,255);SDL_RenderClear(renderer);rrhk_menu_draw(renderer);
            SDL_GetRendererOutputSize(renderer,&w,&h);
            SDL_Surface *rows=SDL_CreateRGBSurfaceWithFormat(0,w,h,32,SDL_PIXELFORMAT_ARGB8888);
            char *base=SDL_GetBasePath(),name[4096];snprintf(name,sizeof(name),"%smenu-options.bmp",base?base:"");
            check(rows&&SDL_RenderReadPixels(renderer,NULL,rows->format->format,rows->pixels,rows->pitch)==0&&SDL_SaveBMP(rows,name)==0,"the options page captured");
            if(rows)SDL_FreeSurface(rows);SDL_free(base);ui->menu=RRHK_MENU_HELP;
        }
        rrhk_help_scroll(20);SDL_SetRenderDrawColor(renderer,0,0,0,255);SDL_RenderClear(renderer);rrhk_menu_draw(renderer);
        {
            int w,h;SDL_GetRendererOutputSize(renderer,&w,&h);
            SDL_Surface *preview=SDL_CreateRGBSurfaceWithFormat(0,w,h,32,SDL_PIXELFORMAT_ARGB8888);
            char *base=SDL_GetBasePath(),name[4096];snprintf(name,sizeof(name),"%smenu-preview.bmp",base?base:"");
            check(preview&&SDL_RenderReadPixels(renderer,NULL,preview->format->format,preview->pixels,preview->pitch)==0&&SDL_SaveBMP(preview,name)==0,"menu preview captured from the actual SDL renderer");
            if(preview)SDL_FreeSurface(preview);SDL_free(base);
        }
        ui->menu=0;
        /* What a fresh process finds: the kit's settings and the legacy layout of the first host. */
        ui->player=0;ui->row=X_A;ui->gamepad_page=0;ui->keys[0][X_A]=SDL_GetScancodeFromKey(SDLK_z);rrhk_store_binding();
        ui->row=X_PAUSE;ui->gamepad_page=1;ui->buttons[0][X_PAUSE]=SDL_CONTROLLER_BUTTON_LEFTSTICK;rrhk_store_binding();ui->gamepad_page=0;
        rr_display_save(ui->ini_file,ui->data_dir,L"X68000",L"filter",3);rr_display_save(ui->ini_file,ui->data_dir,L"X68000",L"display_mode",1);
        {wchar_t one[2]=L"1";rr_ini_set(L"Interface",L"language",rr_language_wide(1),ui->ini_file);rr_ini_set(L"X68000",L"autofire",one,ui->ini_file);}
        guest_keyboard=true;ui->autofire=1;player_store_exit();
        {char text[8192]="";size_t n=0;char narrow[4096];FILE *f;
         rr_to_utf8(ui->ini_file,narrow,sizeof(narrow));
         f=fopen(narrow,"rb");if(f){n=fread(text,1,sizeof(text)-1,f);fclose(f);}text[n]=0;
         check(strstr(text,"p0_key4=")&&strstr(text,"p0_pad7=")&&strstr(text,"[X68000]"),"bindings keep the layout of the first host: [X68000] p<player>_key<n> and p<player>_pad<n>");
         check(!strstr(text,"guest_keyboard="),"the keyboard's owner is no longer a console-wide preference");}
    }
    player_shutdown();rr_menu_shutdown();SDL_DestroyRenderer(renderer);SDL_DestroyWindow(window);SDL_Quit();
    printf("{\"checks\":%u,\"failures\":%u,\"fresh_process\":%s}\n",checks,failures,verify?"true":"false");
    return failures?1:0;
}
