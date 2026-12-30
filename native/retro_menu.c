#include "retro_menu.h"
#include "font6x10.h"
#include "font10x20.h"
#include <stdint.h>
#include <string.h>
#include "runtime_i18n.h"
#include "runtime_catalog.inc"

/* Layout stays on the 256x192 grid; text uses five by ten cells, so every
 * function key gets its own help line and controls fit on one page. */
enum { GW = 5, GH = 10, FONT_COLUMNS = 16, FONT_ROWS = 7, FONT_MAX_UNIT = 16 };      /* six rows of characters, one of signs */
/* Atlas cell width in pixels: at 1x the 6x10 bitmap keeps its spacing column
 * and is narrowed to five pixels when drawn. */
static int cell_width(int unit) { return unit < 2 ? 6 : GW * unit; }
static SDL_Renderer *font_renderer;
static SDL_Texture *font;
static int font_unit;
/* The font of the unit used before (G1, 6 December 2026: the host kit's panel and its notices draw at two units in one frame):
 * kept, so that going back to it swaps two textures instead of building one each time. */
static SDL_Texture *spare_font;
static int spare_unit;
static int language_id;

int rr_language_from_code(const char *code) {
    if (code) for (int i=0;i<RR_LANGUAGE_COUNT;++i)
        if (code[0]==rr_language_codes[i][0] && code[1]==rr_language_codes[i][1] &&
            (!code[2] || code[2]=='-' || code[2]=='_')) return i;
    return 0;
}
int rr_language_from_wide(const wchar_t *code) {
    char code_bytes[3] = {0,0,0};
    if (code && code[0] && code[1] && (!code[2] || code[2]=='-' || code[2]=='_')) {
        code_bytes[0]=(char)code[0]; code_bytes[1]=(char)code[1];
    }
    return rr_language_from_code(code_bytes);
}
const char *rr_language_code(int id) { return rr_language_codes[id>=0 && id<RR_LANGUAGE_COUNT?id:0]; }
const wchar_t *rr_language_wide(int id) {
    static const wchar_t *codes[]={L"en",L"fr",L"it",L"es",L"de",L"zh",L"ja",L"ru"};
    return codes[id>=0 && id<RR_LANGUAGE_COUNT?id:0];
}
const char *rr_language_name(int id) { return rr_language_names[id>=0 && id<RR_LANGUAGE_COUNT?id:0]; }
int rr_language_next(int id) { return id>=0 && id<RR_LANGUAGE_COUNT?(id+1)%RR_LANGUAGE_COUNT:0; }
void rr_language_set(int id) { language_id=id>=0 && id<RR_LANGUAGE_COUNT?id:0; }
int rr_language_get(void) { return language_id; }
/* The owners' word tables (rr_words_add): a game links its machine's, at most a few. */
enum { RR_WORD_TABLES = 4 };
static const char *const *word_rows[RR_WORD_TABLES];
static size_t word_counts[RR_WORD_TABLES], word_tables;
void rr_words_add(const char *const *rows, size_t count) {
    if (!rows || !count) return;
    for (size_t i=0;i<word_tables;++i) if (word_rows[i]==rows) return;
    if (word_tables<RR_WORD_TABLES) { word_rows[word_tables]=rows; word_counts[word_tables++]=count; }
}
/* One table's translation of `en` (rows of RR_LANGUAGE_COUNT texts, sorted by the English one), NULL when it has none. */
static const char *find_word(const char *const *rows, size_t count, int id, const char *en) {
    size_t lo=0,hi=count;
    while(lo<hi) {
        size_t at=lo+(hi-lo)/2; int cmp=strcmp(en,rows[at*RR_LANGUAGE_COUNT]);
        if (!cmp) return rows[at*RR_LANGUAGE_COUNT+id];
        if (cmp>0) lo=at+1; else hi=at;
    }
    return NULL;
}
const char *rr_translate(int id, const char *en, const char *fr) {
    if (!en) return "";
    if (id<=0 || id>=RR_LANGUAGE_COUNT) return en;
    const char *found=find_word(&rr_translations[0][0],sizeof(rr_translations)/sizeof(rr_translations[0]),id,en);
    for (size_t i=0;!found && i<word_tables;++i) found=find_word(word_rows[i],word_counts[i],id,en);
    return found?found:id==1 && fr?fr:en;
}
const char *rr_tr(const char *en) { return rr_translate(language_id,en,NULL); }

/* The signs of a PlayStation pad's face buttons (D73), in SDL's order A, B, X, Y: Cross, Circle, Square, Triangle. Drawn for this program in the two fonts'
 * cells, so that they stand in a line of text at every size: one character each, codes 1 to 4 (RR_MENU_SIGN). */
enum { SIGNS = 4 };
static const unsigned char sign6x10[SIGNS][10] = {
    {0x00, 0x00, 0x11, 0x0a, 0x04, 0x0a, 0x11, 0x00, 0x00, 0x00},
    {0x00, 0x00, 0x0e, 0x11, 0x11, 0x11, 0x0e, 0x00, 0x00, 0x00},
    {0x00, 0x00, 0x1f, 0x11, 0x11, 0x11, 0x1f, 0x00, 0x00, 0x00},
    {0x00, 0x00, 0x04, 0x0a, 0x0a, 0x11, 0x1f, 0x00, 0x00, 0x00}};
static const unsigned short sign10x20[SIGNS][20] = {
    {0x000, 0x000, 0x000, 0x000, 0x000, 0x303, 0x186, 0x0cc, 0x078, 0x030, 0x078, 0x0cc, 0x186, 0x303, 0x201, 0x000, 0x000, 0x000, 0x000, 0x000},
    {0x000, 0x000, 0x000, 0x000, 0x000, 0x078, 0x1fe, 0x186, 0x303, 0x303, 0x303, 0x303, 0x186, 0x1fe, 0x078, 0x000, 0x000, 0x000, 0x000, 0x000},
    {0x000, 0x000, 0x000, 0x000, 0x000, 0x3ff, 0x3ff, 0x303, 0x303, 0x303, 0x303, 0x303, 0x303, 0x3ff, 0x3ff, 0x000, 0x000, 0x000, 0x000, 0x000},
    {0x000, 0x000, 0x000, 0x000, 0x000, 0x030, 0x030, 0x078, 0x078, 0x0cc, 0x0cc, 0x186, 0x186, 0x3ff, 0x3ff, 0x000, 0x000, 0x000, 0x000, 0x000}};
static const char *const sign_text[SIGNS] = {"\1", "\2", "\3", "\4"};
static bool pad_signs;
void rr_menu_pad_signs(bool on) { pad_signs = on; }

/* Strict UTF-8 decoding keeps damaged settings/key names from consuming the
 * following byte. Games draw ASCII only: Latin-1 letters lose their accents
 * and any other character becomes '?', one cell each. */
static uint32_t next_code(const char **text) {
    const unsigned char *s=(const unsigned char*)*text;
    uint32_t c=*s; unsigned count=1;
    if(c>=0xc2 && c<=0xdf) { c&=31; count=2; }
    else if(c>=0xe0 && c<=0xef) { c&=15; count=3; }
    else if(c>=0xf0 && c<=0xf4) { c&=7; count=4; }
    else if(c>=128) { ++*text; return '?'; }
    for(unsigned i=1;i<count;++i) {
        if((s[i]&0xc0)!=0x80) { ++*text; return '?'; }
        c=(c<<6)|(s[i]&63);
    }
    if ((count==2 && c<128) || (count==3 && c<2048) ||
        (count==4 && c<65536) || c>0x10ffff || (c>=0xd800 && c<=0xdfff)) { ++*text; return '?'; }
    *text+=count; return c;
}
static char ascii_code(uint32_t c) {
    static const char latin1[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYTsaaaaaaaceeeeiiiidnooooo/ouuuuyty";
    if((c>=32 && c<127) || (c>=1 && c<=SIGNS)) return (char)c;
    if(c>=0xc0 && c<=0xff) return latin1[c-0xc0];
    return '?';
}
/* Text as a game draws it: UTF-8 in, one ASCII character a code point out (accents dropped, anything else '?'), at most cap - 1
 * of them; returns how many. The multiplayer chat keeps what the player typed this way, so what is sent is what was seen. */
size_t rr_menu_ascii_text(const char *text, char *out, size_t cap) {
    size_t n=0;
    if(!out || !cap) return 0;
    while(text && *text && n+1<cap) out[n++]=ascii_code(next_code(&text));
    out[n]=0;
    return n;
}
int rr_menu_text_width(const char *text) {
    int width=0;
    if(!text)return 0;
    while(*text) { next_code(&text); width+=GW; }
    return width;
}

#ifndef RR_RECOMP_VERSION
#define RR_RECOMP_VERSION "dev"
#endif
const char *rr_menu_build_label(void) { return "Retro-Recomp v" RR_RECOMP_VERSION; }

/* The version sits at the right of the title row, clear of the bottom hints. It is the end of the whole label, so that « Retro-Recomp v… »
 * stays in every game's executable: the converter reads a game's release there when its report is lost (compiled_games.LABEL). */
void rr_menu_build_footer(SDL_Renderer *renderer, int ox, int oy, int unit) {
    const char *label = rr_menu_build_label() + sizeof "Retro-Recomp " - 1;
    int width = (int)strlen(label) * GW;
    rr_menu_text(renderer, ox, oy, unit, 242 - width, 12, label, RR_MENU_HINT);
}

/* Each 10x20 bitmap is drawn into a 5u x 10u cell by area coverage: solid
 * strokes stay solid and only their edges blend. Scale 1 keeps the original
 * 6x10 font. */
static SDL_Texture *build_font(SDL_Renderer *renderer, int unit) {
    int cw=cell_width(unit), ch=GH*unit, w=FONT_COLUMNS*cw, h=FONT_ROWS*ch;
    uint32_t *pixels=SDL_calloc((size_t)w*h,sizeof(uint32_t));
    if(!pixels) return NULL;
    for(int c=32;c<128+SIGNS;++c) {
        int ox=((c-32)%FONT_COLUMNS)*cw, oy=((c-32)/FONT_COLUMNS)*ch;
        const unsigned char *small=c<128?rr_font6x10[c-32]:sign6x10[c-128];
        const unsigned short *large=c<128?rr_font10x20[c-32]:sign10x20[c-128];
        if(unit<2) {
            for(int y=0;y<10;++y) for(int x=0;x<cw;++x)
                if(small[y]&(1u<<x)) pixels[(oy+y)*w+ox+x]=0xffffffffu;
            continue;
        }
        /* Source pixel sx spans [sx*cw,(sx+1)*cw) and target pixel tx spans
         * [tx*10,(tx+1)*10) on a common grid; likewise rows with 20 and ch. */
        for(int ty=0;ty<ch;++ty) for(int tx=0;tx<cw;++tx) {
            unsigned area=0;
            for(int sy=ty*20/ch;sy<20 && sy*ch<(ty+1)*20;++sy) {
                unsigned short row=large[sy];
                if(!row) continue;
                int top=SDL_max(sy*ch,ty*20), bottom=SDL_min((sy+1)*ch,(ty+1)*20);
                for(int sx=tx*10/cw;sx<10 && sx*cw<(tx+1)*10;++sx) if(row&(1u<<sx)) {
                    int left=SDL_max(sx*cw,tx*10), right=SDL_min((sx+1)*cw,(tx+1)*10);
                    area+=(unsigned)((right-left)*(bottom-top));
                }
            }
            if(area) pixels[(oy+ty)*w+ox+tx]=((area*255u+100u)/200u<<24)|0xffffffu;
        }
    }
    SDL_Texture *texture=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_ARGB8888,SDL_TEXTUREACCESS_STATIC,w,h);
    if(texture) {
        SDL_UpdateTexture(texture,NULL,pixels,w*4);
        SDL_SetTextureBlendMode(texture,SDL_BLENDMODE_BLEND);
        SDL_SetTextureScaleMode(texture,SDL_ScaleModeLinear); /* only lines shrunk to fit */
    }
    SDL_free(pixels);
    return texture;
}

static bool use_font_unit(int unit) {
    unit=SDL_clamp(unit,1,FONT_MAX_UNIT);
    if(font && font_unit==unit) return true;
    if(spare_font && spare_unit==unit) {
        SDL_Texture *texture=spare_font; spare_font=font; spare_unit=font_unit; font=texture; font_unit=unit;
        return true;
    }
    SDL_Texture *texture=font_renderer?build_font(font_renderer,unit):NULL;
    if(!texture) return font!=NULL;
    if(spare_font) SDL_DestroyTexture(spare_font);
    spare_font=font; spare_unit=font_unit;
    font=texture; font_unit=unit;
    return true;
}

bool rr_menu_init(SDL_Renderer *renderer) {
    rr_menu_shutdown();
    font_renderer=renderer;
    int x, y, unit=1;
    if(renderer) rr_menu_layout(renderer,&x,&y,&unit);
    if(!use_font_unit(unit)) { font_renderer=NULL; return false; }
    return true;
}

void rr_menu_shutdown(void) {
    if (font) SDL_DestroyTexture(font);
    if (spare_font) SDL_DestroyTexture(spare_font);
    font = spare_font = NULL; font_unit = spare_unit = 0; font_renderer = NULL;
}

void rr_menu_layout(SDL_Renderer *renderer, int *x, int *y, int *scale) {
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    int k = SDL_min(w / 256, h / 192); if (k < 1) k = 1;
    *x = (w - 256 * k) / 2; *y = (h - 192 * k) / 2; *scale = k;
}
/* G1 (Arthur, 6 December 2026, choice B): the same canvas at `percent` of the window, centred, the game visible around it. The
 * window's own fit is s = min(w / 256, h / 192) (not floored); the unit stays whole (the font and the pixel art keep their sharp
 * edges): the whole unit whose share k / s lies between percent - 6 and percent + 9 (60 to 75 % for 66) and is the nearest to
 * `percent`; where no whole unit lands there (1280 x 720: 2 is 53 %, 3 is 80 %), the nearest to `percent`, the smaller on a tie.
 * Never under 2 where the window fits 2 or more (a small window keeps its text readable), never past rr_menu_layout's. */
int rr_menu_panel_unit(int w, int h, int percent) {
    const double fit = SDL_min(w / 256.0, h / 192.0);
    int full = SDL_min(w / 256, h / 192); if (full < 1) full = 1;
    if (percent <= 0 || percent >= 100 || full <= 2) return full;
    const double want = fit * percent / 100.0, low = fit * (percent - 6) / 100.0, high = fit * (percent + 9) / 100.0;
    int best = 0;
    for (int k = 2; k <= full; ++k)
        if (k >= low - 1e-9 && k <= high + 1e-9 && (!best || SDL_fabs(k - want) < SDL_fabs(best - want))) best = k;
    if (!best) {
        best = 2;
        for (int k = 2; k <= full; ++k) if (SDL_fabs(k - want) < SDL_fabs(best - want) - 1e-9) best = k;
    }
    return best;
}
static int drawn_x, drawn_y, drawn_unit;
static bool listing;                   /* the menus are drawing: what can be pressed is listed (rr_menu_hot) */
void rr_menu_panel_layout(SDL_Renderer *renderer, int percent, int *x, int *y, int *scale) {
    int w, h; SDL_GetRendererOutputSize(renderer, &w, &h);
    const int k = rr_menu_panel_unit(w, h, percent);
    *x = (w - 256 * k) / 2; *y = (h - 192 * k) / 2; *scale = k;
    if (listing) { drawn_x = *x; drawn_y = *y; drawn_unit = k; }
}

void rr_menu_box(SDL_Renderer *r, int ox, int oy, int unit,
                 int x, int y, int w, int h, int red, int green, int blue, int alpha) {
    if (!r) return;      /* a page measuring itself (rr_menu_extent) */
    SDL_Rect rect = {ox + x * unit, oy + y * unit, w * unit, h * unit};
    SDL_SetRenderDrawColor(r, red, green, blue, alpha); SDL_RenderFillRect(r, &rect);
}

void rr_menu_text(SDL_Renderer *r, int ox, int oy, int unit,
                  int x, int y, const char *s, int red, int green, int blue) {
    rr_menu_text_fit(r, ox, oy, unit, x, y, 242 - x, s, red, green, blue);
}
/* Text wider than `available` cells is narrowed to fit, never clipped. */
void rr_menu_text_fit(SDL_Renderer *r, int ox, int oy, int unit, int x, int y,
                      int available, const char *s, int red, int green, int blue) {
    if (s) rr_menu_text_plain(r, ox, oy, unit, x, y, available, rr_tr(s), red, green, blue);
}
/* The same without a look-up in the catalogue: for text that is already translated (a part of a translated line, a key's
 * name), which must not be translated a second time ("Enter" is itself an entry). */
static int text_bottom, text_tops[64], text_lines;
void rr_menu_extent_reset(void) { text_bottom = 0; text_lines = 0; }
int rr_menu_extent(void) { return text_bottom; }
int rr_menu_extent_lines(int *tops, int max) {
    const int n = text_lines < max ? text_lines : max;
    for (int i = 0; i < n; ++i) tops[i] = text_tops[i];
    return n;
}
static void extent_line(int y) {      /* the distinct tops of the text drawn, in order */
    int i = 0;
    while (i < text_lines && text_tops[i] < y) ++i;
    if ((i < text_lines && text_tops[i] == y) || text_lines >= (int)(sizeof text_tops / sizeof text_tops[0])) return;
    memmove(text_tops + i + 1, text_tops + i, (size_t)(text_lines - i) * sizeof text_tops[0]);
    text_tops[i] = y; ++text_lines;
}
void rr_menu_text_plain(SDL_Renderer *r, int ox, int oy, int unit, int x, int y,
                        int available, const char *s, int red, int green, int blue) {
    if (s && *s) { if (y + GH > text_bottom) text_bottom = y + GH; extent_line(y); }   /* counted even with no renderer: a page measuring itself */
    if (!s || r != font_renderer || !use_font_unit(unit)) return;
    SDL_SetTextureColorMod(font, red, green, blue);
    int width=rr_menu_text_width(s), offset=0;
    if(available<=0 || width<=0)return;
    double fit=width>available?(double)available/width:1.0;
    int cw=cell_width(font_unit), ch=GH*font_unit;
    while(*s) {
        char c=ascii_code(next_code(&s));
        const int cell=c<=SIGNS?96+c-1:c-32;
        SDL_Rect source={(cell%FONT_COLUMNS)*cw,(cell/FONT_COLUMNS)*ch,cw,ch};
        int left=(int)(offset*unit*fit),right=(int)((offset+GW)*unit*fit);
        int height=SDL_max(1,(int)(GH*unit*fit));
        SDL_Rect dest={ox+x*unit+left,oy+y*unit+(GH*unit-height)/2,SDL_max(1,right-left),height};
        SDL_RenderCopy(r,font,&source,&dest); offset+=GW;
    }
}

void rr_menu_begin(SDL_Renderer *r, int ox, int oy, int unit) {
    SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(r, 0, 0, 0, 180); SDL_RenderFillRect(r, NULL);
    rr_menu_box(r, ox, oy, unit, 6, 6, 244, 180, RR_MENU_PANEL_RGB, 255);
    rr_menu_box(r, ox, oy, unit, 6, 6, 244, 2, RR_MENU_GOLD, 255);
}

/* G1: the panel of rr_menu_panel_layout. The veil covers its canvas only (the panel's dark edge), so the game stays as it is
 * around it, as Arthur's sheet en-jeu/01 B shows. */
void rr_menu_begin_panel(SDL_Renderer *r, int ox, int oy, int unit) {
    SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_BLEND);
    rr_menu_box(r, ox, oy, unit, 0, 0, 256, 192, 0, 0, 0, 180);
    rr_menu_box(r, ox, oy, unit, 6, 6, 244, 180, RR_MENU_PANEL_RGB, 255);
    rr_menu_box(r, ox, oy, unit, 6, 6, 244, 2, RR_MENU_GOLD, 255);
}

/* A list that scrolls (Arthur, 6 December 2026: « une petite flèche en bas à droite qui indique qu'il y a des options qu'on peut
 * faire défiler »): a small gold arrow at the right edge, x 244 to 248, pointing down on the line `bottom` while rows lie below,
 * and up on the line `top` while rows lie above; nothing when everything fits. `top` and `bottom` are lines' tops, in units. */
static RrMenuHot hot[RR_MENU_HOTS];
static int hots;
static bool more[2], by_touch, fresh, buttons_above;      /* buttons_above: a line of buttons drawn at RR_MENU_HINT_LINE */
void rr_menu_hot_begin(bool by_finger) { hots = 0; more[0] = more[1] = false; by_touch = by_finger; listing = fresh = true; buttons_above = false; }
void rr_menu_hot_end(void) { by_touch = listing = false; }
bool rr_menu_hot_fresh(void) { const bool was = fresh; fresh = false; return was; }
void rr_menu_hot(int ox, int oy, int unit, int x, int y, int w, int h, int *row, int value, int key) {
    if (!listing || hots >= RR_MENU_HOTS) return;
    hot[hots++] = (RrMenuHot){ox + x * unit, oy + y * unit, w * unit, h * unit, row, value, NULL, 0, key, NULL, false};
}
void rr_menu_hot_also(int *row, int value) { if (listing && hots) { hot[hots - 1].row2 = row; hot[hots - 1].value2 = value; } }
void rr_menu_hot_flag(bool *flag, bool on) { if (listing && hots) { hot[hots - 1].flag = flag; hot[hots - 1].on = on; } }
void rr_menu_shown_layout(int *ox, int *oy, int *unit) { *ox = drawn_x; *oy = drawn_y; *unit = drawn_unit; }
const RrMenuHot *rr_menu_hot_at(int x, int y) {
    for (int i = hots - 1; i >= 0; --i)      /* the one drawn last is on top */
        if (x >= hot[i].x && y >= hot[i].y && x < hot[i].x + hot[i].w && y < hot[i].y + hot[i].h) return &hot[i];
    return NULL;
}
const RrMenuHot *rr_menu_hot_edge(bool last) {
    const RrMenuHot *best = NULL;
    for (int i = 0; i < hots; ++i)
        if (hot[i].row && (!best || (hot[i].row == best->row && (last ? hot[i].value > best->value : hot[i].value < best->value)))) best = &hot[i];
    return best;
}
bool rr_menu_more(bool below) { return more[below]; }
bool rr_menu_touch(void) { return by_touch; }

int rr_menu_window(int *first, int row, int count, int shown) {
    if (row < *first) *first = row;
    if (row >= *first + shown) *first = row - shown + 1;
    if (*first > count - shown) *first = count - shown;
    if (*first < 0) *first = 0;
    return *first;
}
void rr_menu_scroll_marks(SDL_Renderer *r, int ox, int oy, int unit, int top, int bottom, bool above, bool below) {
    if (listing) { more[0] = above; more[1] = below; }
    for (int i = 0; i < 3; ++i) {
        if (above) rr_menu_box(r, ox, oy, unit, 246 - i, top + 3 + i, 1 + 2 * i, 1, RR_MENU_GOLD, 255);
        if (below) rr_menu_box(r, ox, oy, unit, 244 + i, bottom + 4 + i, 5 - 2 * i, 1, RR_MENU_GOLD, 255);
    }
}

void rr_menu_end(SDL_Renderer *r) { SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_NONE); }
/* F2 pages: title at the left, one small square per page at the right.
 * Pages up to the current one are filled, the current one brightest. */
void rr_menu_page_header(SDL_Renderer *r, int ox, int oy, int unit, const char *title, int page, int count) {
    int left = 243 - count * 9;
    rr_menu_text_fit(r, ox, oy, unit, 14, 12, count > 0 ? left - 20 : 228, title, RR_MENU_GOLD);
    for (int i = 0; i < count; ++i) {
        int x = left + i * 9;
        if (i < page) rr_menu_box(r, ox, oy, unit, x, 14, 6, 6, RR_MENU_HINT, 255);
        else if (i == page) rr_menu_box(r, ox, oy, unit, x, 14, 6, 6, RR_MENU_ACCENT, 255);
        else {
            rr_menu_box(r, ox, oy, unit, x, 14, 6, 1, RR_MENU_HINT, 255);
            rr_menu_box(r, ox, oy, unit, x, 19, 6, 1, RR_MENU_HINT, 255);
            rr_menu_box(r, ox, oy, unit, x, 15, 1, 4, RR_MENU_HINT, 255);
            rr_menu_box(r, ox, oy, unit, x + 5, 15, 1, 4, RR_MENU_HINT, 255);
        }
    }
}

/* ---- Pixel art of the menus (1.7.4): icons, block letters, key caps, notice plates ----
 * Drawn by hand on the menu grid and kept as packed rows, about 1.3 KB in all: no image file, no texture.
 * An icon row is 2 bits a cell, cell x in bits 2x and 2x+1: 0 nothing, 1 line, 2 fill, 3 highlight. The Retro-Recomp mark
 * uses the same bits for its plate, border, white and gold, with its four corner cells left out. */
static const uint64_t icon_keyboard[18] = {
    0x0ull, 0x0ull, 0x155555555555554ull, 0x6aaaaaaaaaaaaa9ull, 0x6aaaaaaaaaaaaa9ull, 0x6a5965965965969ull, 0x6a5965965965969ull,
    0x6aaaaaaaaaaaaa9ull, 0x6965965965965a9ull, 0x6965965965965a9ull, 0x6aaaaaaaaaaaaa9ull, 0x6965bfffffe5969ull,
    0x6965bfffffe5969ull, 0x6aaaaaaaaaaaaa9ull, 0x6aaaaaaaaaaaaa9ull, 0x155555555555554ull, 0x0ull, 0x0ull};
static const uint64_t icon_gamepad[18] = {
    0x0ull, 0x0ull, 0x155555555555554ull, 0x6aaaaaaaaaaaaa9ull, 0x6aafaaaaaaaaaa9ull, 0x6aafaaaaaaa5aa9ull, 0x6aaaaaaaaaa5aa9ull,
    0x6afafa5a5a555a9ull, 0x6afafaaaaa555a9ull, 0x6aaaaaaaaaa5aa9ull, 0x6aafaaaaaaa5aa9ull, 0x6aafaaaaaaaaaa9ull,
    0x1aaa9555556aaa4ull, 0x1aaa9000006aaa4ull, 0x1aaa9000006aaa4ull, 0x1aaa9000006aaa4ull, 0x55540000015550ull, 0x0ull};
static const uint64_t icon_options[18] = {
    0x0ull, 0x0ull, 0x154000ull, 0x1f4000ull, 0x2aaaaaaaa9f5554ull, 0x1f4000ull, 0x154000ull, 0x154000000000ull,
    0x1f4000000000ull, 0x2aa9f5555555554ull, 0x1f4000000000ull, 0x154000000000ull, 0x55000000ull, 0x7d000000ull,
    0x2aaaaaa7d555554ull, 0x7d000000ull, 0x55000000ull, 0x0ull};
static const uint64_t icon_pointer[18] = {
    0xf0000000ull, 0xf0000000ull, 0x15f5400000ull, 0x140f0140000ull, 0x400f0010000ull, 0x1000f0004000ull, 0x100000004000ull,
    0x100000004000ull, 0xfffc0503fff00ull, 0xfffc0503fff00ull, 0x100000004000ull, 0x100000004000ull, 0x1000f0004000ull,
    0x400f0010000ull, 0x140f0140000ull, 0x15f5400000ull, 0xf0000000ull, 0xf0000000ull};
static const uint64_t icon_switches[18] = {
    0x0ull, 0x0ull, 0x155555555555554ull, 0x6aaaaaaaaaaaaa9ull, 0x6a5656565656569ull, 0x6a4676764646769ull, 0x6a4676764646769ull,
    0x6a4676764646769ull, 0x6a4676764646769ull, 0x6a7646467676469ull, 0x6a7646467676469ull, 0x6a7646467676469ull,
    0x6a7646467676469ull, 0x6a5656565656569ull, 0x6aaaaaaaaaaaaa9ull, 0x155555555555554ull, 0x0ull, 0x0ull};
/* The mark: R and its mirror image, the line and the triangle of the logo. Drawn in tools/prepare_logo.py (MENU). */
static const uint64_t icon_logo[10] = {
    0x55402aaull, 0x5050a0aull, 0x5050a0aull, 0x55402aaull, 0x55000aaull, 0x514028aull, 0x5050a0aull,
    0x0ull, 0xaa154aaull, 0x5000ull};
static const uint64_t icon_keyboard_small[9] = {
    0x55555554ull, 0x1aaaaaaa9ull, 0x199999999ull, 0x1aaaaaaa9ull, 0x199999999ull, 0x1aaaaaaa9ull, 0x1abffffa9ull, 0x1aaaaaaa9ull,
    0x55555554ull};
static const uint64_t icon_gamepad_small[9] = {
    0x55555554ull, 0x1aaaaaaa9ull, 0x1abaaaa69ull, 0x1aaaaa959ull, 0x1aeaaaa69ull, 0xaaaaaaa8ull, 0x1a95555a9ull, 0x1a90001a9ull,
    0x54000054ull};
static const uint64_t icon_options_small[9] = {
    0x3f00ull, 0x2aaaabf55ull, 0x3f00ull, 0x3f00000ull, 0x2abf55555ull, 0x3f00000ull, 0x3f000ull, 0x2aaabf555ull, 0x3f000ull};
/* 1.7.6: the F2 tile of the graphics page (D14), a 3D shape on a screen. */
static const uint64_t icon_graphics[18] = {
    0x15555555555540ull, 0x1aaaaaaaaaaa40ull, 0x1aaaaaaaaaaa40ull, 0x1aaaaa7eaaaa40ull, 0x1aaaa97faaaa40ull, 0x1aaaa57feaaa40ull, 0x1aaa957ffaaa40ull, 0x1aaa557ffeaa40ull, 0x1aa9557fffaa40ull,
    0x1aa5557fffea40ull, 0x1a95557ffffa40ull, 0x1a55557ffffe40ull, 0x1aaaaaaaaaaa40ull, 0x15555555555540ull, 0x555000000ull, 0x55555550000ull, 0x0ull, 0x0ull};
/* The F2 tile of the multiplayer chat (shown in a session only), a speech bubble with lines of text. */
static const uint64_t icon_chat[18] = {
    0x0ull, 0x0ull, 0x55555555555550ull, 0x1aaaaaaaaaaaaa4ull, 0x1aaaaaaaaaaaaa4ull, 0x1aaaaffeffbffa4ull, 0x1aaaaaaaaaaaaa4ull, 0x1aabffbfffeffa4ull, 0x1aaaaaaaaaaaaa4ull,
    0x1aaaaaaffbfffa4ull, 0x1aaaaaaaaaaaaa4ull, 0x55555555a95550ull, 0x690000ull, 0x1a4000ull, 0x69000ull, 0x15000ull, 0x0ull, 0x0ull};
/* 1.9.0: the F2 tile that quits the game (the same "Quit? No / Yes" as Esc), a door and an arrow out of it. */
static const uint64_t icon_exit[18] = {
    0x0ull, 0x0ull, 0x55555500ull, 0x6aaaa900ull, 0x6aaaa900ull, 0x300006aaaa900ull, 0xf00006aaaa900ull, 0xfffff06aaaa900ull, 0x3fffff06baaa900ull,
    0xfffff06baaa900ull, 0xf00006aaaa900ull, 0x300006aaaa900ull, 0x6aaaa900ull, 0x6aaaa900ull, 0x6aaaa900ull, 0x55555500ull, 0x0ull, 0x0ull};
/* 1.9.0: the F2 tile that restarts the game (Shift+F1, the pad's Restart combination): two arcs of a ring, each with its
 * arrowhead (Arthur's pick, 20 Nov 2026). Rasterised from geometry on this grid: a band of three cells from radius 4 to 7
 * around the point between cells 14/15 and rows 8/9, the quarters from nine to twelve o'clock and from three to six, cut
 * square; the heads (accent) axis-aligned, 7 x 4 cells, at twelve pointing right and at six pointing left. */
static const uint64_t icon_restart[18] = {
    0xc0000000ull, 0x3c0000000ull, 0xfd5000000ull, 0x3fd5400000ull, 0xfd5500000ull, 0x3c1540000ull, 0xc0550000ull, 0x150000ull,
    0x150000ull, 0x54000000000ull, 0x54000000000ull, 0x55030000000ull, 0x1543c000000ull, 0x557f000000ull, 0x157fc00000ull,
    0x57f000000ull, 0x3c000000ull, 0x30000000ull};
/* 1.9.0, multiplayer in turns (session ABI 9): pass the controller, give it (the host), everyone at once / turns (the host). */
static const uint64_t icon_pass[18] = {
    0x0ull, 0x0ull, 0x0ull, 0x0ull, 0x0ull, 0x5555550ull, 0x1aaaaaa4ull, 0x3000001aaaaaa4ull, 0xf000001aeaaba4ull,
    0x3fffffc1aaaafe4ull, 0xf000001baaaba4ull, 0x3000001aaaaaa4ull, 0x5555550ull, 0x5000050ull, 0x0ull, 0x0ull, 0x0ull, 0x0ull};
static const uint64_t icon_give[18] = {
    0x0ull, 0x0ull, 0x0ull, 0x0ull, 0x15400000000000ull, 0x1a400000155554ull, 0x1a4000006aaaa9ull, 0x154030006aaaa9ull,
    0xf0006baae9ull, 0x1543fffc6aabf9ull, 0x6a90f0006eaae9ull, 0x1aaa430006aaaa9ull, 0x555550000155554ull, 0x140014ull, 0x0ull,
    0x0ull, 0x0ull, 0x0ull};
static const uint64_t icon_sharing[18] = {
    0x0ull, 0x0ull, 0x0ull, 0x0ull, 0x5500c00001540ull, 0x6903c00001a40ull, 0x690fffff01a40ull, 0x5503c00001540ull,
    0xc00000000ull, 0x5500003001540ull, 0x1aa40003c06a90ull, 0x6aa9fffff1aaa4ull, 0x155554003c55555ull, 0x3000000ull, 0x0ull,
    0x0ull, 0x0ull, 0x0ull};
/* 1.9.0: the F2 tile that opens the players' controls (Arthur, 20 Nov 2026): the small keyboard behind, the small pad in front,
 * cut out of it by one empty cell. */
static const uint64_t icon_controls[18] = {
    0x0ull, 0x555555540ull, 0x1aaaaaaa90ull, 0x1999999990ull, 0x1aaaaaaa90ull, 0x1999999990ull, 0x1aaaaaaa90ull, 0x3ffa90ull,
    0x155555550aaa90ull, 0x6aaaaaaa455540ull, 0x6aeaaa9a400000ull, 0x6aaaaa56400000ull, 0x6baaaa9a400000ull,
    0x2aaaaaaa000000ull, 0x6a55556a400000ull, 0x6a40006a400000ull, 0x15000015000000ull, 0x0ull};
/* 1.9.0: the F2 tile of the display mode (F4's cycle), one picture a mode on the Graphics tile's monitor: a window with its title
 * bar on the desktop; pixel perfect, a picture with margins all round; fit, the full height with bars at the sides; stretched,
 * the whole screen. */
static const uint64_t icon_display_window[18] = {
    0x15555555555540ull, 0x1aaaaaaaaaaa40ull, 0x1a955555556a40ull, 0x1a97f555556a40ull, 0x1a955555556a40ull,
    0x1a9aaaaaaa6a40ull, 0x1a9aaaaaaa6a40ull, 0x1a9aaaaaaa6a40ull, 0x1a9aaaaaaa6a40ull, 0x1a9aaaaaaa6a40ull,
    0x1a9aaaaaaa6a40ull, 0x1a955555556a40ull, 0x1aaaaaaaaaaa40ull, 0x15555555555540ull, 0x555000000ull, 0x55555550000ull,
    0x0ull, 0x0ull};
static const uint64_t icon_display_pixel[18] = {
    0x15555555555540ull, 0x1aaaaaaaaaaa40ull, 0x1aaaaaaaaaaa40ull, 0x1aabfffffeaa40ull, 0x1aabfffffeaa40ull,
    0x1aabfffffeaa40ull, 0x1aabfffffeaa40ull, 0x1aabfffffeaa40ull, 0x1aabfffffeaa40ull, 0x1aabfffffeaa40ull,
    0x1aabfffffeaa40ull, 0x1aaaaaaaaaaa40ull, 0x1aaaaaaaaaaa40ull, 0x15555555555540ull, 0x555000000ull, 0x55555550000ull,
    0x0ull, 0x0ull};
static const uint64_t icon_display_fit[18] = {
    0x15555555555540ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull,
    0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull,
    0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x1abfffffffea40ull, 0x15555555555540ull, 0x555000000ull, 0x55555550000ull,
    0x0ull, 0x0ull};
static const uint64_t icon_display_stretch[18] = {
    0x15555555555540ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull,
    0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull,
    0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x1fffffffffff40ull, 0x15555555555540ull, 0x555000000ull, 0x55555550000ull,
    0x0ull, 0x0ull};
/* D40: the F2 Controls tile of the wheel and the pedals, a steering wheel (a ring around the point between cells 14/15 and rows
 * 8/9, its hub and three spokes). */
static const uint64_t icon_wheel[18] = {
    0x555000000ull, 0x5aaa500000ull, 0x1a956a40000ull, 0x69401690000ull, 0x1a40001a4000ull, 0x190000064000ull,
    0x6900f0069000ull, 0x6403fc019000ull, 0x655fff559000ull, 0x655fff559000ull, 0x6403fc019000ull, 0x6900f0069000ull,
    0x190050064000ull, 0x1a40501a4000ull, 0x69451690000ull, 0x1a956a40000ull, 0x5aaa500000ull, 0x555000000ull};
/* D47: the F2 tile of a mouse game's Pointer page, a mouse: its body, the two buttons with the left one lit, the cable. */
static const uint64_t icon_mouse[18] = {
    0x1400000000ull, 0x500000000ull, 0x140000000ull, 0x50000000ull, 0x5555500000ull, 0x16a5a940000ull, 0x1aa5fe40000ull,
    0x1aa5fe40000ull, 0x1aa5fe40000ull, 0x15555540000ull, 0x1aaaaa40000ull, 0x1aaaaa40000ull, 0x1aaaaa40000ull,
    0x1aaaaa40000ull, 0x1aaaaa40000ull, 0x1aaaaa40000ull, 0x16aaa940000ull, 0x5555500000ull};
/* 4 December 2026 (Arthur: a drawn pistol, not the crosshair): the F2 Controls tile of a gun's page, a pistol seen from the side,
 * its barrel to the right: the slide and its two sights, the grip, the trigger guard; the muzzle and the trigger lit. Drawn by
 * hand; the drawing and its packing script are kept with the interface notes. */
static const uint64_t icon_pistol[18] = {
    0x0ull, 0x0ull, 0x4000000001000ull, 0x55555555555500ull, 0x6aaaaaaaaaa900ull, 0xeaaaaaaaaaa900ull, 0x6aaaaaaaaaa900ull,
    0x55555555555500ull, 0x401aaa400ull, 0x431aaa400ull, 0x4c06aa900ull, 0x5555aa900ull, 0x1aaa40ull, 0x1aaa40ull,
    0x6aa90ull, 0x155550ull, 0x0ull, 0x0ull};
/* The F2 tile of the save menu: a floppy disk, its shutter (accent) at the top and its label at the bottom. */
static const uint64_t icon_saves[18] = {
    0x0ull, 0x15555554000ull, 0x5fffffa4000ull, 0x16ffaffa4000ull, 0x1affaffa4000ull, 0x1affaffa4000ull, 0x1afffffa4000ull,
    0x1aaaaaaa4000ull, 0x1aaaaaaa4000ull, 0x195555564000ull, 0x190000064000ull, 0x191555464000ull, 0x190000064000ull,
    0x190155464000ull, 0x190000064000ull, 0x190000064000ull, 0x155555554000ull, 0x0ull};
/* The F2 tile that opens the F1 page: a question mark (accent) in a ring. */
static const uint64_t icon_help[18] = {
    0x0ull, 0x555000000ull, 0x5aaa500000ull, 0x1aaaaa40000ull, 0x1abfea40000ull, 0x6afafa90000ull, 0x6afafa90000ull,
    0x6afaaa90000ull, 0x6abeaa90000ull, 0x6aafaa90000ull, 0x6aafaa90000ull, 0x6aaaaa90000ull, 0x6aafaa90000ull,
    0x1aafaa40000ull, 0x1aaaaa40000ull, 0x5aaa500000ull, 0x555000000ull, 0x0ull};
/* A bundle's game (docs/BUNDLES.md, 6 December 2026): the F2 tile « Switch game », two cartridges with their labels, an arrow each way. */
static const uint64_t icon_switch_game[18] = {
    0x0ull, 0x0ull, 0x0ull, 0x155550000055554ull, 0x1aaa9000006aaa4ull, 0x1bff9000006ffe4ull, 0x1bff90c0006ffe4ull, 0x1bff93d5546ffe4ull,
    0x1aaa90c0006aaa4ull, 0x1aaa9000006aaa4ull, 0x1aaa9000306aaa4ull, 0x1aaa91557c6aaa4ull, 0x1aaa9000306aaa4ull, 0x16aa5000005aa94ull,
    0x55540000015550ull, 0x0ull, 0x0ull, 0x0ull};
/* <row icons> */
/* Row icons (1.7.5): 9 x 9, at the left of the rows of the control, options and graphics pages. Drawn by hand (the drawing
 * and its packing script are kept with the interface notes); a face button is the ring with its letters drawn inside. */
static const uint64_t icon_row_up[9] = {0x300ull, 0xfc0ull, 0x3ff0ull, 0x540ull, 0x15655ull, 0x1aaa9ull, 0x15655ull, 0x640ull, 0x540ull};
static const uint64_t icon_row_down[9] = {0x540ull, 0x640ull, 0x15655ull, 0x1aaa9ull, 0x15655ull, 0x540ull, 0x3ff0ull, 0xfc0ull, 0x300ull};
static const uint64_t icon_row_left[9] = {0x1500ull, 0x1900ull, 0x1930ull, 0x1597cull, 0x1aa7full, 0x1597cull, 0x1930ull, 0x1900ull, 0x1500ull};
static const uint64_t icon_row_right[9] = {0x150ull, 0x190ull, 0x3190ull, 0xf595ull, 0x3f6a9ull, 0xf595ull, 0x3190ull, 0x190ull, 0x150ull};
static const uint64_t icon_row_button[9] = {0x1550ull, 0x6aa4ull, 0x1aaa9ull, 0x1aaa9ull, 0x1aaa9ull, 0x1aaa9ull, 0x1aaa9ull, 0x6aa4ull, 0x1550ull};
static const uint64_t icon_row_start[9] = {0x0ull, 0x5554ull, 0x1aaa9ull, 0x1aae9ull, 0x1abe9ull, 0x1aae9ull, 0x1aaa9ull, 0x5554ull, 0x0ull};
static const uint64_t icon_row_select[9] = {0x0ull, 0x0ull, 0x5554ull, 0x1aaa9ull, 0x1bff9ull, 0x1aaa9ull, 0x5554ull, 0x0ull, 0x0ull};
static const uint64_t icon_row_coin[9] = {0x1550ull, 0x7ff4ull, 0x1f67dull, 0x1da9dull, 0x1db9dull, 0x1da9dull, 0x1f67dull, 0x7ff4ull, 0x1550ull};
static const uint64_t icon_row_pause[9] = {0x0ull, 0x5454ull, 0x7474ull, 0x7474ull, 0x7474ull, 0x7474ull, 0x7474ull, 0x5454ull, 0x0ull};
static const uint64_t icon_row_quit[9] = {0x100ull, 0x4304ull, 0x1c30dull, 0x1c30dull, 0x1c00dull, 0x1c00dull, 0x7034ull, 0x1fd0ull, 0x540ull};
static const uint64_t icon_row_restart[9] = {0x5540ull, 0x7a90ull, 0x7f24ull, 0x4009ull, 0x9ull, 0x4009ull, 0x6024ull, 0x1a90ull, 0x540ull};
static const uint64_t icon_row_save[9] = {0x1555ull, 0x7ff9ull, 0x1bff9ull, 0x1aaa9ull, 0x1aba9ull, 0x1aba9ull, 0x1bff9ull, 0x1afe9ull, 0x15755ull};
static const uint64_t icon_row_load[9] = {0x54ull, 0x155a9ull, 0x1aaa9ull, 0x1aba9ull, 0x1afe9ull, 0x1bff9ull, 0x1aba9ull, 0x1aba9ull, 0x15555ull};
static const uint64_t icon_row_gamepad[9] = {0x0ull, 0x5554ull, 0x1aaa9ull, 0x19ab9ull, 0x166fdull, 0x19ab9ull, 0x1a569ull, 0x5014ull, 0x0ull};
static const uint64_t icon_row_stick[9] = {0x1550ull, 0x6aa4ull, 0x1a029ull, 0x18009ull, 0x18309ull, 0x18009ull, 0x1a029ull, 0x6aa4ull, 0x1550ull};
static const uint64_t icon_row_keyboard[9] = {0x0ull, 0x0ull, 0x15555ull, 0x19999ull, 0x15555ull, 0x19999ull, 0x1bff9ull, 0x15555ull, 0x0ull};
static const uint64_t icon_row_filter[9] = {0x15555ull, 0x1bebdull, 0x1bebdull, 0x1ebe9ull, 0x1ebe9ull, 0x1bebdull, 0x1bebdull, 0x15555ull, 0x0ull};
static const uint64_t icon_row_display[9] = {0x15555ull, 0x1aaa9ull, 0x16ab9ull, 0x1aaa9ull, 0x1aaa9ull, 0x15555ull, 0x540ull, 0x5554ull, 0x0ull};
static const uint64_t icon_row_autofire[9] = {0x0ull, 0xc0cull, 0x3f3full, 0x33f3full, 0x33f3full, 0x11515ull, 0x11919ull, 0x11515ull, 0x0ull};
static const uint64_t icon_row_language[9] = {0x5554ull, 0x1aaa9ull, 0x1bbb9ull, 0x1aaa9ull, 0x15654ull, 0x640ull, 0x140ull, 0x40ull, 0x0ull};
static const uint64_t icon_row_record[9] = {0x1550ull, 0x6aa4ull, 0x1afe9ull, 0x1bff9ull, 0x1bff9ull, 0x1bff9ull, 0x1afe9ull, 0x6aa4ull, 0x1550ull};
static const uint64_t icon_row_wave[9] = {0x0ull, 0x14ull, 0x69ull, 0x10041ull, 0x4100ull, 0x1400ull, 0x0ull, 0x15555ull, 0xccccull};
static const uint64_t icon_row_volume[9] = {0x0ull, 0x40ull, 0x3050ull, 0xd015ull, 0xd319ull, 0xd015ull, 0x3050ull, 0x40ull, 0x0ull};
static const uint64_t icon_row_sound[9] = {0x15540ull, 0x1ff40ull, 0x10040ull, 0x10040ull, 0x10040ull, 0x15054ull, 0x1f47dull, 0x1f47dull, 0x5014ull};
static const uint64_t icon_row_headphones[9] = {0x1550ull, 0x4004ull, 0x10001ull, 0x10001ull, 0x15015ull, 0x1d01dull, 0x1d01dull, 0x15015ull, 0x0ull};
static const uint64_t icon_row_fkey[9] = {0x15555ull, 0x1aaa9ull, 0x1bff9ull, 0x16ab9ull, 0x16ff9ull, 0x16ab9ull, 0x16ab9ull, 0x15555ull, 0x5554ull};
static const uint64_t icon_row_reminder[9] = {0x300ull, 0x540ull, 0x1a90ull, 0x1a90ull, 0x6aa4ull, 0x6aa4ull, 0x15555ull, 0x300ull, 0x0ull};
static const uint64_t icon_row_speed[9] = {0x0ull, 0x101ull, 0x505ull, 0x1d1dull, 0x7d7dull, 0x1d1dull, 0x505ull, 0x101ull, 0x0ull};
static const uint64_t icon_row_rumble[9] = {0x0ull, 0x1550ull, 0x36aa7ull, 0x6ee4ull, 0x36aa7ull, 0x6ee4ull, 0x36aa7ull, 0x1550ull, 0x0ull};
static const uint64_t icon_row_restore[9] = {0x5540ull, 0x7a90ull, 0x7f24ull, 0x4309ull, 0xfc9ull, 0x4309ull, 0x6024ull, 0x1a90ull, 0x540ull};
static const uint64_t icon_row_port_mouse[9] = {0x1550ull, 0x7df4ull, 0x5554ull, 0x6aa4ull, 0x1550ull, 0x100ull, 0x15555ull, 0x6ee4ull, 0x1550ull};
static const uint64_t icon_row_port_joystick[9] = {0xf00ull, 0xf00ull, 0x100ull, 0x100ull, 0xd550ull, 0x1a90ull, 0x15555ull, 0x6ee4ull, 0x1550ull};
static const uint64_t icon_row_exit[9] = {0x155ull, 0x1a9ull, 0x31a9ull, 0xf1a9ull, 0x3fff9ull, 0xf1a9ull, 0x31a9ull, 0x1a9ull, 0x155ull};
static const uint64_t icon_row_palette[9] = {0x5554ull, 0x1bbb9ull, 0x1aaa9ull, 0x196b9ull, 0x146a9ull, 0x5b9ull, 0x69ull, 0x14ull, 0x0ull};
static const uint64_t icon_row_sprite[9] = {0x4004ull, 0x1010ull, 0x5554ull, 0x17575ull, 0x15555ull, 0x11551ull, 0x11011ull, 0x440ull, 0x0ull};
static const uint64_t icon_row_dip[9] = {0x0ull, 0x4444ull, 0x15555ull, 0x1eeadull, 0x1eeedull, 0x1aae9ull, 0x15555ull, 0x4444ull, 0x0ull};
static const uint64_t icon_row_disk[9] = {0x1555ull, 0x5bf9ull, 0x1abf9ull, 0x1aaa9ull, 0x19559ull, 0x19fd9ull, 0x19fd9ull, 0x19559ull, 0x15555ull};
static const uint64_t icon_row_mouse[9] = {0x100ull, 0x40ull, 0x1550ull, 0x7df4ull, 0x5554ull, 0x6aa4ull, 0x6aa4ull, 0x6aa4ull, 0x1550ull};
static const uint64_t icon_row_help[9] = {0x1550ull, 0x6fe4ull, 0x1bab9ull, 0x1aea9ull, 0x1aba9ull, 0x1aba9ull, 0x1aaa9ull, 0x6ba4ull, 0x1550ull};
static const uint64_t icon_row_sliders[9] = {0x14ull, 0x1557dull, 0x14ull, 0x1400ull, 0x15f55ull, 0x1400ull, 0x140ull, 0x157d5ull, 0x140ull};
static const uint64_t icon_row_maxspeed[9] = {0x0ull, 0x14101ull, 0x14505ull, 0x15d1dull, 0x17d7dull, 0x15d1dull, 0x14505ull, 0x14101ull, 0x0ull};
static const uint64_t icon_row_graphics[9] = {0x15555ull, 0x1aaa9ull, 0x1aba9ull, 0x1a5e9ull, 0x195f9ull, 0x1aaa9ull, 0x15555ull, 0x540ull, 0x5554ull};
static const uint64_t icon_row_widescreen[9] = {0x0ull, 0x15555ull, 0x1aaa9ull, 0x1bab9ull, 0x1fffdull, 0x1bab9ull, 0x1aaa9ull, 0x15555ull, 0x0ull};
/* 1.7.7 (HOST_KIT D30): Sync to display, a screen and its refresh wave */
static const uint64_t icon_row_sync[9] = {0x15555ull, 0x1aaa9ull, 0x1eae9ull, 0x1bbb9ull, 0x1aeadull, 0x15555ull, 0x540ull, 0x5554ull, 0x0ull};
/* D43: Screenshot, a camera */
static const uint64_t icon_row_camera[9] = {0x150ull, 0x15555ull, 0x1aaa9ull, 0x1afe9ull, 0x1ade9ull, 0x1afe9ull, 0x1aaa9ull, 0x15555ull, 0x0ull};
static const uint64_t icon_row_generic[9] = {0x0ull, 0x540ull, 0x1fd0ull, 0x7ef4ull, 0x1fabdull, 0x7ef4ull, 0x1fd0ull, 0x540ull, 0x0ull};
/* 3 x 5 letters of the face buttons, bit (row * 3 + x): i the narrow I of II to IV, ^ o [ x the PlayStation shapes. */
static const char row_letter_chars[] = "ABCXYZLRI123456DKPSFGHMEVi^o[x";
static const uint16_t row_letters[] = {0x5bea, 0x3aeb, 0x624e, 0x5aad, 0x24ad, 0x72a7, 0x7249, 0x5aeb, 0x7497, 0x749a, 0x72a3, 0x38a3, 0x49ed, 0x38cf, 0x7bce,
    0x3b6b, 0x5aed, 0x12eb, 0x388e, 0x12cf, 0x6b4e, 0x5bed, 0x5bfd, 0x72cf, 0x2b6d, 0x1249, 0xf50, 0x550, 0xf78, 0xaa8};
/* </row icons> */
static const struct { const uint64_t *rows; unsigned char w, h; } icons[RR_ICON_COUNT] = {
    {icon_keyboard, 30, 18}, {icon_gamepad, 30, 18}, {icon_options, 30, 18}, {icon_pointer, 30, 18}, {icon_switches, 30, 18},
    {icon_logo, 14, 10}, {icon_keyboard_small, 17, 9}, {icon_gamepad_small, 17, 9}, {icon_options_small, 17, 9},
    {icon_graphics, 30, 18}, {icon_chat, 30, 18}, {icon_exit, 30, 18}, {icon_restart, 30, 18},
    {icon_pass, 30, 18}, {icon_give, 30, 18}, {icon_sharing, 30, 18},
    {icon_controls, 30, 18}, {icon_display_window, 30, 18}, {icon_display_pixel, 30, 18}, {icon_display_fit, 30, 18},
    {icon_display_stretch, 30, 18}, {icon_wheel, 30, 18}, {icon_mouse, 30, 18}, {icon_pistol, 30, 18}, {icon_saves, 30, 18},
    {icon_help, 30, 18}, {icon_switch_game, 30, 18},
    /* <row table> */
    {icon_row_up, 9, 9}, {icon_row_down, 9, 9}, {icon_row_left, 9, 9}, {icon_row_right, 9, 9}, {icon_row_button, 9, 9},
    {icon_row_start, 9, 9}, {icon_row_select, 9, 9}, {icon_row_coin, 9, 9}, {icon_row_pause, 9, 9}, {icon_row_quit, 9, 9},
    {icon_row_restart, 9, 9}, {icon_row_save, 9, 9}, {icon_row_load, 9, 9}, {icon_row_gamepad, 9, 9}, {icon_row_stick, 9, 9},
    {icon_row_keyboard, 9, 9}, {icon_row_filter, 9, 9}, {icon_row_display, 9, 9}, {icon_row_autofire, 9, 9},
    {icon_row_language, 9, 9}, {icon_row_record, 9, 9}, {icon_row_wave, 9, 9}, {icon_row_volume, 9, 9},
    {icon_row_sound, 9, 9}, {icon_row_headphones, 9, 9}, {icon_row_fkey, 9, 9}, {icon_row_reminder, 9, 9},
    {icon_row_speed, 9, 9}, {icon_row_rumble, 9, 9}, {icon_row_restore, 9, 9}, {icon_row_port_mouse, 9, 9},
    {icon_row_port_joystick, 9, 9}, {icon_row_exit, 9, 9}, {icon_row_palette, 9, 9}, {icon_row_sprite, 9, 9},
    {icon_row_dip, 9, 9}, {icon_row_disk, 9, 9}, {icon_row_mouse, 9, 9}, {icon_row_help, 9, 9}, {icon_row_sliders, 9, 9},
    {icon_row_maxspeed, 9, 9}, {icon_row_graphics, 9, 9}, {icon_row_widescreen, 9, 9}, {icon_row_sync, 9, 9}, {icon_row_camera, 9, 9},
    {icon_row_generic, 9, 9}
    /* </row table> */};
int rr_menu_icon_width(int icon) { return icon >= 0 && icon < RR_ICON_COUNT ? icons[icon].w : 0; }

/* The value of one cell, -1 for a cell that is not drawn (value 0). */
static int icon_cell(int icon, int row, int cx) {
    const int value = (int)((icons[icon].rows[row] >> (2 * cx)) & 3);
    return value ? value : -1;
}

void rr_menu_icon(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int icon, bool dim) {
    static const unsigned char bright[4][3] = {{0, 0, 0}, {RR_MENU_GOLD}, {RR_MENU_SHADE}, {RR_MENU_ACCENT}};
    static const unsigned char faded[4][3] = {{0, 0, 0}, {RR_MENU_HINT}, {32, 27, 16}, {RR_MENU_HINT}};
    static const unsigned char mark[4][3] = {{0, 0, 0}, {RR_MENU_GOLD}, {240, 240, 240}};
    if (icon < 0 || icon >= RR_ICON_COUNT) return;
    const unsigned char (*colors)[3] = icon == RR_ICON_LOGO ? mark : dim ? faded : bright;
    const int w = icons[icon].w, h = icons[icon].h;
    for (int row = 0; row < h; ++row)
        for (int cx = 0; cx < w;) {      /* one rectangle per run of equal cells */
            const int value = icon_cell(icon, row, cx);
            int end = cx + 1;
            while (end < w && icon_cell(icon, row, end) == value) ++end;
            if (value >= 0)
                rr_menu_box(r, ox, oy, unit, x + cx, y + row, end - cx, 1, colors[value][0], colors[value][1], colors[value][2], 255);
            cx = end;
        }
}

bool rr_menu_button_letters(const char *letters) {
    if (!letters || !letters[0] || strlen(letters) > 3) return false;
    for (const char *c = letters; *c; ++c) if (!strchr(row_letter_chars, *c)) return false;
    return true;
}
void rr_menu_button(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, const char *letters) {
    rr_menu_icon(r, ox, oy, unit, x, y, RR_ICON_ROW_BUTTON, false);
    if (!rr_menu_button_letters(letters)) return;
    /* centred in the ring's seven inner cells, rows 2 to 6: three cells a letter (one for the narrow i), a cell apart */
    int width = -1;
    for (const char *c = letters; *c; ++c) width += (*c == 'i' ? 1 : 3) + 1;
    int lx = x + 1 + (7 - width) / 2;
    for (const char *c = letters; *c; ++c) {
        const unsigned bits = row_letters[strchr(row_letter_chars, *c) - row_letter_chars];
        for (int row = 0; row < 5; ++row)
            for (int cx = 0; cx < 3; ++cx)
                if (bits & (1u << (row * 3 + cx))) rr_menu_box(r, ox, oy, unit, lx + cx, y + 2 + row, 1, 1, RR_MENU_ACCENT, 255);
        lx += (*c == 'i' ? 1 : 3) + 1;
    }
}

/* Block letters, 5 rows of up to 5 cells: bit (row * 5 + x), the width in bits 28-30. Upper case, digits and a few signs. */
static const char block_chars[] = " +-./0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZ";
static const uint32_t block_glyphs[] = {
    0x20000000, 0x30011c40, 0x30001c00, 0x10100000, 0x50111110, 0x50e9d72e, 0x30710862, 0x51f0ba0f, 0x50f83a0f, 0x50847d29,
    0x50f83c3f, 0x50e8bc2e, 0x5042221f, 0x50e8ba2e, 0x50e87a2e, 0x10008020, 0x40201907, 0x5118fe2e, 0x50f8be2f, 0x51e0843e,
    0x50f8c62f, 0x51f0bc3f, 0x5010bc3f, 0x51e8f43e, 0x5118fe31, 0x30710847, 0x5064a11c, 0x51149d31, 0x51f08421, 0x5118d771,
    0x511cd671, 0x50e8c62e, 0x5010be2f, 0x5164d62e, 0x5114be2f, 0x50f8383e, 0x5042109f, 0x50e8c631, 0x50454631, 0x511dd631,
    0x51151151, 0x50421151, 0x51f1111f};
static uint32_t block_glyph(char c) {
    if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
    const char *at = c ? strchr(block_chars, c) : NULL;
    return block_glyphs[at ? at - block_chars : strchr(block_chars, '?') - block_chars];
}
int rr_menu_block_width(const char *text, int k) {
    int width = 0;
    text = rr_tr(text);
    while (*text) width += ((int)(block_glyph(ascii_code(next_code(&text))) >> 28) + 1) * k;
    return width > 0 ? width - k : 0;
}
int rr_menu_block(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int k, const char *text, int red, int green, int blue) {
    const int start = x;
    text = rr_tr(text);
    while (*text) {
        const uint32_t glyph = block_glyph(ascii_code(next_code(&text)));
        const int w = (int)(glyph >> 28);
        for (int row = 0; row < 5; ++row) for (int cx = 0; cx < w; ++cx)
            if (glyph & (1u << (row * 5 + cx))) rr_menu_box(r, ox, oy, unit, x + cx * k, y + row * k, k, k, red, green, blue, 255);
        x += (w + 1) * k;
    }
    return x - start;
}

/* A key cap: the key's name on a lighter plate, one text line tall. Returns its width. */
static int keycap_width(const char *label, size_t length) { (void)label; return (int)length * GW + 4; }
int rr_menu_keycap_width(const char *label) { return label && *label ? keycap_width(label, strlen(label)) : 0; }
static int keycap(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, const char *label, size_t length) {
    char text[40];
    if (length >= sizeof text) length = sizeof text - 1;
    memcpy(text, label, length); text[length] = 0;
    const int w = keycap_width(text, length);
    rr_menu_box(r, ox, oy, unit, x, y, w, 9, RR_MENU_SELECT, 255);
    rr_menu_box(r, ox, oy, unit, x, y + 9, w, 1, RR_MENU_SHADE, 255);
    rr_menu_text_plain(r, ox, oy, unit, x + 2, y, w, text, RR_MENU_ACCENT);
    return w;
}
int rr_menu_keycap(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, const char *label) {
    return keycap(r, ox, oy, unit, x, y, label, strlen(label));
}

/* "Enter: remap | Left/Right: page": each part is a key and what it does. A part counts as a key when it is short and its
 * only spaces sit beside a '/' or a '+' ("Enter / A", "Ctrl+Alt+K"); anything else stays ordinary text. */
typedef struct { const char *key; size_t key_length; const char *word; size_t word_length; } HintPart;
static bool key_like(const char *s, size_t n) {
    if (!n || n > 15) return false;
    for (size_t i = 0; i < n; ++i)
        if (s[i] == ' ' && !((i && (s[i - 1] == '/' || s[i - 1] == '+')) || (i + 1 < n && (s[i + 1] == '/' || s[i + 1] == '+')))) return false;
    return true;
}
static int hint_parts(const char *text, HintPart *parts, int capacity) {
    int count = 0;
    while (*text && count < capacity) {
        const char *end = strstr(text, " | ");
        size_t length = end ? (size_t)(end - text) : strlen(text);
        HintPart part = {NULL, 0, text, length};
        const char *colon = memchr(text, ':', length);
        if (colon) {
            size_t key = (size_t)(colon - text);
            while (key && text[key - 1] == ' ') --key;
            if (key_like(text, key)) {
                const char *word = colon + 1;
                while (word < text + length && *word == ' ') ++word;
                part.key = text; part.key_length = key; part.word = word; part.word_length = (size_t)(text + length - word);
            }
        }
        while (part.word_length && part.word[part.word_length - 1] == ' ') --part.word_length;
        parts[count++] = part;
        text = end ? end + 3 : text + length;
    }
    return count;
}
/* The A, B, X and Y of a hint's keys are the pad's (« Enter / A », « Del/X »): a PlayStation pad in hand shows its signs, one character for one. A letter
 * after a « + » is a key of the keyboard (« Ctrl + X »). */
static const char *hint_signs(const char *text, char *out, size_t size) {
    static const char names[] = "ABXY";
    HintPart parts[6];
    if (!pad_signs || strlen(text) >= size) return text;
    strcpy(out, text);
    const int count = hint_parts(text, parts, 6);
    for (int i = 0; i < count; ++i) for (size_t k = 0; k < parts[i].key_length; ++k) {
        const char *key = parts[i].key, *at = strchr(names, key[k]);
        size_t before = k, after = k + 1;
        while (before && key[before - 1] == ' ') --before;
        while (after < parts[i].key_length && key[after] == ' ') ++after;
        if (at && (!before || key[before - 1] == '/') && (after == parts[i].key_length || key[after] == '/')) out[key + k - text] = sign_text[at - names][0];
    }
    return out;
}
static int hint_width(const HintPart *parts, int count) {
    int width = 0;
    for (int i = 0; i < count; ++i)
        width += (parts[i].key ? keycap_width(parts[i].key, parts[i].key_length) + (parts[i].word_length ? 3 : 0) : 0) +
                 (int)parts[i].word_length * GW + (i + 1 < count ? 8 : 0);
    return width;
}
int rr_menu_hints_width(const char *text) {
    HintPart parts[6];
    text = rr_tr(text);
    return hint_width(parts, hint_parts(text, parts, 6));
}
/* Draws the line from x; wider than `available`, it is drawn as plain narrowed text instead (never clipped). */
/* The key a hint names, in the five languages of the games: what a press on the hint sends (0: nothing it could send, the arrows). */
static int hint_key(const char *key, size_t length) {
    static const struct { const char *name; int key; } names[] = {
        {"Enter", SDL_SCANCODE_RETURN}, {"Entree", SDL_SCANCODE_RETURN}, {"Invio", SDL_SCANCODE_RETURN}, {"Intro", SDL_SCANCODE_RETURN}, {"Eingabe", SDL_SCANCODE_RETURN},
        {"Esc", SDL_SCANCODE_ESCAPE}, {"Echap", SDL_SCANCODE_ESCAPE}, {"Delete", SDL_SCANCODE_DELETE}, {"Del", SDL_SCANCODE_DELETE},
        {"Suppr", SDL_SCANCODE_DELETE}, {"Canc", SDL_SCANCODE_DELETE}, {"Supr", SDL_SCANCODE_DELETE}, {"Entf", SDL_SCANCODE_DELETE},
        {"S", SDL_SCANCODE_S}, {"K", SDL_SCANCODE_K}, {"-", SDL_SCANCODE_MINUS}, {"Home", SDL_SCANCODE_HOME}, {"Inizio", SDL_SCANCODE_HOME},
        {"Inicio", SDL_SCANCODE_HOME}, {"Pos1", SDL_SCANCODE_HOME}, {"Debut", SDL_SCANCODE_HOME},
        {"A", RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_A)}, {"B", RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_B)},
        {"X", RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_X)}, {"Y", RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_Y)},
        {"Start", RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_START)},
        {"Left/Right", SDL_SCANCODE_LEFT}, {"</>", SDL_SCANCODE_LEFT}, {"Space", SDL_SCANCODE_SPACE}, {"Espace", SDL_SCANCODE_SPACE}, {"Spazio", SDL_SCANCODE_SPACE},
        {"Espacio", SDL_SCANCODE_SPACE}, {"Leertaste", SDL_SCANCODE_SPACE}, {"Gauche/Droite", SDL_SCANCODE_LEFT}, {"Sinistra/Destra", SDL_SCANCODE_LEFT},
        {"Izquierda/Derecha", SDL_SCANCODE_LEFT}, {"Izq/Der", SDL_SCANCODE_LEFT}, {"Izq./Der.", SDL_SCANCODE_LEFT}, {"Sin./Des.", SDL_SCANCODE_LEFT}, {"Links/Rechts", SDL_SCANCODE_LEFT}};
    for (int whole = 1; whole >= 0; --whole) {
        size_t n = length;
        if (!whole) for (n = 0; n < length && key[n] != '/' && key[n] != ' '; ++n) {}      /* « Enter / A »: the first way */
        if (n == 1 && key[0] >= 1 && key[0] <= SIGNS) return RR_MENU_HOT_PAD(SDL_CONTROLLER_BUTTON_A + key[0] - 1);
        for (size_t i = 0; i < sizeof names / sizeof *names; ++i)
            if (strlen(names[i].name) == n && !strncmp(names[i].name, key, n))
                return names[i].key;
    }
    return 0;
}
static void button_plate(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int w) {
    rr_menu_box(r, ox, oy, unit, x, y - 2, w, 13, RR_MENU_SHADE, 255);
    rr_menu_box(r, ox, oy, unit, x + 1, y - 1, w - 2, 11, RR_MENU_SELECT, 255);
}
static void button_word(char *out, size_t size, const char *word, size_t length) {
    if (length >= size) length = size - 1;
    memcpy(out, word, length); out[length] = 0;
    if (out[0] >= 'a' && out[0] <= 'z') out[0] = (char)(out[0] - 'a' + 'A');
}
void rr_menu_touch_button(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int w, const char *word, int key) {
    char text[100];
    button_word(text, sizeof text, word, strlen(word));
    int inside = rr_menu_text_width(text);
    if (inside > w - 8) inside = w - 8;
    button_plate(r, ox, oy, unit, x, y, w);
    rr_menu_text_plain(r, ox, oy, unit, x + (w - inside) / 2, y, inside, text, RR_MENU_ACCENT);
    rr_menu_hot(ox, oy, unit, x - 1, y - 5, w + 2, 21, NULL, 0, key);
}
/* By finger: only what a press can do, each on a plate of its own, a page turned by the two arrows around its word. */
/* The last line of a page, a little lower under a line of buttons, which is taller than a line of keys. */
int rr_menu_last_line(void) { return RR_MENU_LAST_LINE + (buttons_above ? 5 : 0); }
static void hint_buttons(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int available, const HintPart *parts, int count) {
    int keys[6], width = 0, plates = 0, shown = 0, gap = 10;
    const int above = y == RR_MENU_HINT_LINE || buttons_above ? 2 : 5;      /* what a press takes over the plate: nothing of the row above it */
    if (y == RR_MENU_HINT_LINE) { buttons_above = true; y += 2; }      /* clear of the list's last row */
    for (int i = 0; i < count; ++i) {
        keys[i] = parts[i].key && parts[i].word_length ? hint_key(parts[i].key, parts[i].key_length) : 0;
        if (keys[i]) { width += (int)parts[i].word_length * GW; plates += 10 + (keys[i] == SDL_SCANCODE_LEFT ? 16 : 0); ++shown; }
    }
    while (gap > 2 && width + plates + (shown - 1) * gap > available) --gap;
    int room = available - plates - (shown - 1) * gap;      /* the words narrow when they do not fit */
    if (room > width) room = width;
    for (int i = 0; i < count; ++i) {
        if (!keys[i]) continue;
        const bool pages = keys[i] == SDL_SCANCODE_LEFT;
        char word[100];
        button_word(word, sizeof word, parts[i].word, parts[i].word_length);
        const int inside = (int)parts[i].word_length * GW * room / width, w = inside + 10 + (pages ? 16 : 0);
        button_plate(r, ox, oy, unit, x, y, w);
        rr_menu_text_plain(r, ox, oy, unit, x + 5 + (pages ? 8 : 0), y, inside, word, RR_MENU_ACCENT);
        if (pages) {
            rr_menu_text_plain(r, ox, oy, unit, x + 4, y, GW, "<", RR_MENU_ACCENT);
            rr_menu_text_plain(r, ox, oy, unit, x + w - 4 - GW, y, GW, ">", RR_MENU_ACCENT);
            rr_menu_hot(ox, oy, unit, x - 2, y - above, w / 2 + 2, 16 + above, NULL, 0, SDL_SCANCODE_LEFT);
            rr_menu_hot(ox, oy, unit, x + w / 2, y - above, w / 2 + 2, 16 + above, NULL, 0, SDL_SCANCODE_RIGHT);
        } else rr_menu_hot(ox, oy, unit, x - 2, y - above, w + 4, 16 + above, NULL, 0, keys[i]);
        x += w + gap;
    }
}
void rr_menu_hints(SDL_Renderer *r, int ox, int oy, int unit, int x, int y, int available, const char *text, int red, int green, int blue) {
    HintPart parts[6];
    char signed_text[256];
    text = hint_signs(rr_tr(text), signed_text, sizeof signed_text);
    const int count = hint_parts(text, parts, 6);
    if (by_touch) for (int i = 0; i < count; ++i)
        if (parts[i].key && parts[i].word_length && hint_key(parts[i].key, parts[i].key_length)) { hint_buttons(r, ox, oy, unit, x, y, available, parts, count); return; }
    if (hint_width(parts, count) > available) { rr_menu_text_plain(r, ox, oy, unit, x, y, available, text, red, green, blue); return; }
    for (int i = 0; i < count; ++i) {
        char word[100];
        if (parts[i].key) {
            const int key = hint_key(parts[i].key, parts[i].key_length), cap = keycap_width(parts[i].key, parts[i].key_length);
            const int w = cap + (parts[i].word_length ? 3 + (int)parts[i].word_length * GW : 0);
            if (key == SDL_SCANCODE_LEFT) {
                rr_menu_hot(ox, oy, unit, x, y - 1, w / 2, 12, NULL, 0, SDL_SCANCODE_LEFT);
                rr_menu_hot(ox, oy, unit, x + w / 2, y - 1, w - w / 2, 12, NULL, 0, SDL_SCANCODE_RIGHT);
            } else if (key) rr_menu_hot(ox, oy, unit, x, y - 1, w, 12, NULL, 0, key);
            x += keycap(r, ox, oy, unit, x, y, parts[i].key, parts[i].key_length) + (parts[i].word_length ? 3 : 0);
        }
        size_t n = parts[i].word_length < sizeof word ? parts[i].word_length : sizeof word - 1;
        memcpy(word, parts[i].word, n); word[n] = 0;
        rr_menu_text_plain(r, ox, oy, unit, x, y, (int)n * GW, word, red, green, blue);
        x += (int)n * GW + 8;
    }
}

/* A notice over the game: a dark plate with a gold line, centred, as wide as its text (at most the menu's width). An icon may
 * lead it (-1: none). The text is a hint line: its keys are drawn as key caps. */
void rr_menu_plate(SDL_Renderer *r, int ox, int oy, int unit, int y, const char *text, int icon) {
    text = rr_tr(text);
    const int lead = icon >= 0 ? rr_menu_icon_width(icon) + 4 : 0;
    int content = rr_menu_hints_width(text) + lead;
    if (content > 232) content = 232;
    const int width = content + 12, x = (256 - width) / 2;
    SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_BLEND);
    rr_menu_box(r, ox, oy, unit, x, y - 3, width, 16, 0, 0, 0, 215);
    rr_menu_box(r, ox, oy, unit, x, y - 3, width, 1, RR_MENU_GOLD, 255);
    rr_menu_box(r, ox, oy, unit, x, y + 12, width, 1, RR_MENU_SHADE, 255);
    if (icon >= 0) rr_menu_icon(r, ox, oy, unit, x + 6, y, icon, false);
    rr_menu_hints(r, ox, oy, unit, x + 6 + lead, y, content - lead, text, RR_MENU_GOLD);
    SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_NONE);
}

/* The head of a menu. Tall: the mark as high as the title, the title in large block letters, a line under it, the version
 * at the right (help, the F2 menu). Compact: a small icon (-1: none) and the title in small block letters on the title line, for the pages whose
 * rows start at RR_MENU_FIRST_LINE. */
void rr_menu_header(SDL_Renderer *r, int ox, int oy, int unit, const char *title, const char *subtitle) {
    rr_menu_icon(r, ox, oy, unit, 12, 12, RR_ICON_LOGO, false);
    const int width = rr_menu_block_width(title, 2), left = 12 + rr_menu_icon_width(RR_ICON_LOGO) + 5;
    if (width <= 150) rr_menu_block(r, ox, oy, unit, left, 12, 2, title, RR_MENU_GOLD);
    else rr_menu_block(r, ox, oy, unit, left, 14, 1, title, RR_MENU_GOLD);
    if (subtitle) rr_menu_text_fit(r, ox, oy, unit, left, 23, 150, subtitle, RR_MENU_HINT);
    rr_menu_build_footer(r, ox, oy, unit);
}
void rr_menu_header_compact(SDL_Renderer *r, int ox, int oy, int unit, const char *title, int icon) {
    int x = 14;
    if (icon >= 0) { rr_menu_icon(r, ox, oy, unit, x, 11, icon, false); x += rr_menu_icon_width(icon) + 5; }
    if (x + rr_menu_block_width(title, 1) <= 242) rr_menu_block(r, ox, oy, unit, x, 13, 1, title, RR_MENU_GOLD);
    else rr_menu_text_fit(r, ox, oy, unit, x, RR_MENU_TITLE_LINE, 242 - x, title, RR_MENU_GOLD);
}

/* A gamepad button as a player reads it on the pad, not SDL's identifier ("leftstick"): L3. The four directions are
 * translated. */
const char *rr_menu_pad_name(int button) {
    if (pad_signs && button >= SDL_CONTROLLER_BUTTON_A && button <= SDL_CONTROLLER_BUTTON_Y) return sign_text[button - SDL_CONTROLLER_BUTTON_A];
    switch (button) {
    case SDL_CONTROLLER_BUTTON_A: return "A";
    case SDL_CONTROLLER_BUTTON_B: return "B";
    case SDL_CONTROLLER_BUTTON_X: return "X";
    case SDL_CONTROLLER_BUTTON_Y: return "Y";
    case SDL_CONTROLLER_BUTTON_BACK: return "Select";
    case SDL_CONTROLLER_BUTTON_GUIDE: return "Guide";
    case SDL_CONTROLLER_BUTTON_START: return "Start";
    case SDL_CONTROLLER_BUTTON_LEFTSTICK: return "L3";
    case SDL_CONTROLLER_BUTTON_RIGHTSTICK: return "R3";
    case SDL_CONTROLLER_BUTTON_LEFTSHOULDER: return "L1";
    case SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: return "R1";
    case SDL_CONTROLLER_BUTTON_DPAD_UP: return rr_tr("D-pad up");
    case SDL_CONTROLLER_BUTTON_DPAD_DOWN: return rr_tr("D-pad down");
    case SDL_CONTROLLER_BUTTON_DPAD_LEFT: return rr_tr("D-pad left");
    case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: return rr_tr("D-pad right");
    default: {
        const char *name = button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX ?
            SDL_GameControllerGetStringForButton((SDL_GameControllerButton)button) : NULL;
        return name ? name : "-";
    }
    }
}
