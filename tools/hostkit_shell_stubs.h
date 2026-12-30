/* The host kit shell around its input module, for the checks that compile rrhk_input.c (and an adapter) without the rest
 * of the shell: tools/autofire_selftest.py and tools/neogeo_controls_selftest.py. No menu is open, no options page is drawn,
 * no multiplayer session runs, no look is chosen. Include it once, after rrhk_input.c. One copy for both checks: when the
 * shell's input module or an adapter calls a new shell function, it is added here. Original RetroRecomp code: MIT. */
#ifndef RRHK_SHELL_STUBS_H
#define RRHK_SHELL_STUBS_H

/* menu and options */
#ifndef RRHK_STUBS_LINK_RETRO_MENU     /* a check that links native/retro_menu.c has the real one */
void rr_menu_hot(int ox,int oy,int unit,int x,int y,int w,int h,int *row,int value,int key)
    {(void)ox;(void)oy;(void)unit;(void)x;(void)y;(void)w;(void)h;(void)row;(void)value;(void)key;}
void rr_menu_hot_flag(bool *flag,bool on) {(void)flag;(void)on;}
const char *rr_menu_pad_name(int button) {(void)button;return "";}
/* the wheel's page, compiled with the input module and never drawn here */
void rr_menu_box(SDL_Renderer *r,int ox,int oy,int unit,int x,int y,int w,int h,int red,int green,int blue,int alpha)
    {(void)r;(void)ox;(void)oy;(void)unit;(void)x;(void)y;(void)w;(void)h;(void)red;(void)green;(void)blue;(void)alpha;}
void rr_menu_text(SDL_Renderer *r,int ox,int oy,int unit,int x,int y,const char *label,int red,int green,int blue)
    {(void)r;(void)ox;(void)oy;(void)unit;(void)x;(void)y;(void)label;(void)red;(void)green;(void)blue;}
void rr_menu_text_fit(SDL_Renderer *r,int ox,int oy,int unit,int x,int y,int available,const char *label,int red,int green,int blue)
    {(void)available;rr_menu_text(r,ox,oy,unit,x,y,label,red,green,blue);}
void rr_menu_hints(SDL_Renderer *r,int ox,int oy,int unit,int x,int y,int available,const char *text,int red,int green,int blue)
    {rr_menu_text_fit(r,ox,oy,unit,x,y,available,text,red,green,blue);}
void rr_menu_header_compact(SDL_Renderer *r,int ox,int oy,int unit,const char *title,int icon)
    {(void)r;(void)ox;(void)oy;(void)unit;(void)title;(void)icon;}
/* rrhk_bind registers the machine's own word table (native/retro_menu.c, rr_words_add): no table in a check */
void rr_words_add(const char *const *rows,size_t count) {(void)rows;(void)count;}
#endif
void rrhk_notice(const char *text,Uint64 milliseconds) {(void)text;(void)milliseconds;}
void rrhk_pad_unhide(int p) {(void)p;}
bool rrhk_options_hidden(int p,int button) {(void)p;(void)button;return false;}
void rrhk_pad_hide_held(int p) {(void)p;}                       /* D54: the screen-mode question hides what is held (rrhk_options.c) */
void rrhk_pointer_hide_buttons(void) {}                           /* D54, rrhk_pointer.c */
Uint32 rrhk_mouse_shown(Uint32 buttons) {return buttons;}        /* D54: no hidden mouse button in a check (rrhk_pointer.c) */
void rrhk_combo_restore(bool gamepad) {(void)gamepad;}
unsigned rrhk_combo_buttons(void) {return 0;}
static int rrhk_stub_fullscreens;      /* Alt+Enter (D45) */
void rrhk_toggle_fullscreen(void) {++rrhk_stub_fullscreens;}
int rrhk_action_row(void) {return -1;}
bool rrhk_trigger_step(bool down,int value) {(void)down;(void)value;return false;}
void rrhk_option_row_run(RrhkOptionRows *rows,int key,int icon,const char *format,const char *value)
    {(void)rows;(void)key;(void)icon;(void)format;(void)value;}
/* guns and a restarted process: none here */
void rrhk_border_load(void) {}
void rrhk_motion_load(void) {}      /* the gyro and touchpad rows (D47): no sensor in a check */
void rrhk_title_marks(const RrhkMenuCtx *c) {(void)c;}   /* a page reached by the ring (rrhk_menu.c): no menu drawn in a check */
bool rrhk_gun_pad(int p) {(void)p;return false;}
bool rrhk_gun_button(int p,int button) {(void)p;(void)button;return false;}
void rrhk_resume_fresh_child(void) {}
bool rrhk_start_again(const char *argument) { (void)argument; return true; }
void rrhk_environment(const char *name, const char *value) { (void)name; (void)value; }
/* the pads' signs (D73) and the picture's shape (D74): no menu drawn, no window sized in a check */
void rr_menu_pad_signs(bool on) {(void)on;}
SDL_Window *rrhk_window(void) {return NULL;}
int rrhk_shown_width(void) {return rrhk.machine->display_width?rrhk.machine->display_width():rrhk.machine->max_width;}
void rrhk_window_shape_changed(void) {}
/* « Fit the picture » (D65, D67): no bar in a check, so no stick or trigger is held back from the game */
bool rrhk_fit_kept(int p) {(void)p;return false;}
/* the CRT and LCD looks (HOST_KIT D35) */
const char *rrhk_crt_picture_name(int picture) {(void)picture;return "";}
const char *rrhk_crt_style_name(int style) {(void)style;return "";}
const char *rrhk_crt_mask_name(int mask) {(void)mask;return "";}
const char *rrhk_lcd_style_name(int style) {(void)style;return "";}
/* multiplayer */
bool rrhk_session_on;
bool rrhk_session_active(void) {return false;}
int rrhk_session_own_port(void) {return 0;}
bool rrhk_session_no_gun(void) {return false;}
uint16_t rrhk_session_port(int port) {(void)port;return 0;}
void rrhk_session_axes(int port,int16_t axes[RRHK_AXES]) {(void)port;for(int i=0;i<RRHK_AXES;++i)axes[i]=0;}
/* a test run's script (rrhk_script.inc) */
bool rrhk_script_on;
uint16_t rrhk_script_word(int player,uint64_t frame) {(void)player;(void)frame;return 0;}
bool rrhk_script_axes(int player,uint64_t frame,int16_t axes[RRHK_AXES]) {(void)player;(void)frame;for(int i=0;i<RRHK_AXES;++i)axes[i]=0;return false;}

#endif
