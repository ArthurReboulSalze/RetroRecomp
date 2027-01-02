/* The picture of a game on PSXRecomp and the rows of its graphics page (F2, Options), with the words and the starting values of the other core
 * (hostkit/adapters/rrhk_psx.c), over the engine's own renderers. Original RetroRecomp code: MIT; the engine keeps its own terms
 * (licenses/psxrecomp.md).
 *
 * The console is the same in every way of drawing. The engine's CPU renderer always draws its video memory, at 1x and without any
 * enhancement: that is what the game reads back, what a quick state keeps, and the reference of the conversion's checks. The rows add a
 * second picture, which is only shown: on the CPU the engine's larger copy (2x, 4x), on the graphics card its OpenGL surface. The engine has
 * both halves for its own network play (gl_renderer_set_cpu_auth_dual, sw_set_faithful_authority). So a row changes between two frames
 * without a restart, and a quick state goes from one way of drawing to another.
 *
 * The card draws in a window of its own that never shows, and its picture is read back for the kit, which shows it as any other. Without a
 * card, without OpenGL 3.3, or when it stops answering, the CPU draws and the game says so: it goes on.
 *
 * Not here: the engine's FXAA, its widescreen, its textures in high definition. */
#include <SDL.h>
#include <SDL_opengl.h>
#include <stdlib.h>
#include <string.h>
#include "psxr_video.h"
#include "runtime_i18n.h"
#include "cpu_state.h"
#include "gpu.h"
#include "gpu_gl_renderer.h"
#include "gpu_render.h"
#include "gpu_sw_renderer.h"

/* native/psxr_machine/psxr_card.h, a part of the engine's OpenGL renderer */
void rr_display_place(int place[7]);     /* psxr_display.h, a part of its display chip */
void rr_card_opened(void);
int rr_card_multisample(int samples);
void rr_card_texture_filter(int mode);
int rr_card_picture(uint32_t *out, int pitch, int x, int y, int w, int h, int by);

static const char *const renderers[] = {"Graphics card (OpenGL)", "CPU"};
static const char *const resolutions[] = {"1x (native)", "2x", "4x", "8x (graphics card)"};
/* One row for both, as on the other core: Supersampling draws at twice the internal resolution and shows it reduced by two, MSAA gives the
 * edges several samples a point at the internal resolution (psxr_card.h). */
static const char *const antialiasing[] = {"Off", "MSAA 2x", "MSAA 4x", "MSAA 8x", "Supersampling"};
enum { SUPERSAMPLING = 4 };
static const char *const texture_filters[] = {"Off", "Bilinear", "3-point"};
static const char *const switches[] = {"Off", "On"};
static const char *const dithering[] = {"Native", "At the internal resolution", "Off"};
static const char *const aspects[] = {"Corrected", "Uncorrected", "4:3", "NTSC"};
static const char *const crops[] = {"Horizontal and vertical", "Horizontal", "Off"};
enum { RENDERER, RESOLUTION, ANTIALIASING, TEXTURE_FILTER, PGXP, PGXP_TEXTURE, DITHERING, ASPECT, CROP, ROWS };
const RrhkGfxOption video_options[ROWS] = {
    {"Renderer", L"renderer", renderers, 2, 0},
    {"Internal resolution", L"resolution", resolutions, 4, 0},
    {"Anti-aliasing (GPU)", L"antialiasing", antialiasing, 5, 0},
    {"Texture filtering (GPU)", L"texture_filter", texture_filters, 3, 0},
    {"Geometry precision (PGXP)", L"pgxp", switches, 2, 1},
    {"Perspective-correct textures", L"pgxp_texture", switches, 2, 1},
    {"Dithering", L"dithering", dithering, 3, 0},
    {"Aspect ratio", L"aspect", aspects, 4, 0},
    {"Overscan crop", L"crop", crops, 3, 0}};
const int video_option_count = ROWS;
static int chosen[ROWS];        /* the rows' values */
static bool changed;            /* a row did since video_settle */
static bool settled;            /* the rows were read once: a change is now the player's, and is answered */

/* ---- the card ---- */
static SDL_Window *hidden;
static SDL_GLContext context;           /* not NULL: the card draws */
static bool refused;                    /* it could not, or stopped: the CPU until the player asks for the card again */
static int card_scale, card_samples, scale = 1;        /* what the context was opened for (two); the size of the picture shown */
static int reduced = 1;                 /* 2: the card draws at twice that, and its picture is shown reduced by two */
static int unread;                      /* pictures in a row the card did not give */
/* A card that was lost (its driver started again, the PC changed cards) keeps answering: every call is accepted and does nothing, and the engine counts the
 * points it asked for, not those it was given. OpenGL says it when it is asked, and only for a context that was opened to be told. */
#ifndef RR_GL_ADDRESS                   /* the stand-in of tools/psxr_controls has a card that gets lost */
#define RR_GL_ADDRESS SDL_GL_GetProcAddress
#endif
static GLenum (APIENTRY *card_status)(void);
static bool card_lost(void) { return card_status && card_status() != 0; }

/* SDL sends the end of a program when its last window closes, and the card's is one more. */
static int SDLCALL closing(void *unused, SDL_Event *event) {
    (void)unused;
    if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_CLOSE && hidden && rrhk_window() &&
        event->window.windowID == SDL_GetWindowID(rrhk_window())) {
        SDL_Event quit = {.type = SDL_QUIT};
        SDL_PushEvent(&quit);
    }
    return 1;
}

static void card_close(void) {
    if (context) {
        SDL_GL_MakeCurrent(hidden, context);
        gl_renderer_shutdown();         /* the context with it: the engine draws on the CPU alone again */
    }
    context = NULL;
    SDL_DelEventWatch(closing, NULL);
    if (hidden) SDL_DestroyWindow(hidden);
    hidden = NULL;
}

static bool card_open(int wanted, int samples) {
    card_close();
    SDL_GL_ResetAttributes();
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_RESET_NOTIFICATION, SDL_GL_CONTEXT_RESET_LOSE_CONTEXT);       /* SDL leaves it out where the driver has no such thing */
    hidden = SDL_CreateWindow("", 0, 0, 64, 64, SDL_WINDOW_HIDDEN | SDL_WINDOW_OPENGL);
    if (hidden) {
        SDL_AddEventWatch(closing, NULL);
        gl_renderer_set_swap_interval(0);
        gl_renderer_set_cpu_auth_dual(1);
        gr_set_scale(wanted);
        if (gl_renderer_init_context(hidden)) context = SDL_GL_GetCurrentContext();
        rr_card_opened();
        const int given = context && samples > 1 ? rr_card_multisample(samples) : 1;
        if (context && given < samples) fprintf(stderr, "[host] MSAA: the graphics card gives %d samples of %d at this resolution\n", given, samples);
        card_status = NULL;
        if (context) *(void **)&card_status = RR_GL_ADDRESS("glGetGraphicsResetStatus");
        if (context && !card_status) *(void **)&card_status = RR_GL_ADDRESS("glGetGraphicsResetStatusARB");
    }
    if (!context) fprintf(stderr, "[host] graphics card not used: %s\n", *SDL_GetError() ? SDL_GetError() : "its OpenGL is too old");
    SDL_GL_ResetAttributes();           /* the kit's renderer may be OpenGL too (Linux) */
    if (!context) card_close();
    card_scale = wanted;
    card_samples = samples;
    unread = 0;
    return context != NULL;
}

/* ---- the rows ---- */
void video_start(void) {
    /* The engine's OpenGL table with no context yet is its CPU renderer, and learns every setting of the console meanwhile. */
    gr_set_backend(GR_BACKEND_OPENGL);
    gr_init((uint16_t *)gpu_get_vram());
    gr_set_scale(1);
    sw_set_faithful_authority(1);
}

void video_checks(const RrhkMachine *machine) {
    static const char *const values[] = {"renderer=1", "pgxp=0", "pgxp_texture=0", "aspect=2"};
    for (size_t i = 0; i < sizeof values / sizeof *values; ++i) rrhk_gfx_override(machine, values[i]);
    const char *asked = getenv("RR_PSXR_GFX");          /* « renderer=0,resolution=2 »: one run drawn in another way */
    char one[64];
    for (size_t n; asked && *asked; asked += n + (asked[n] == ',')) {
        n = strcspn(asked, ",");
        snprintf(one, sizeof one, "%.*s", (int)n, asked);
        if (!rrhk_gfx_override(machine, one)) fprintf(stderr, "[host] no such graphics option: %s\n", one);
    }
}

/* What a row cannot do is said at once; what it does waits for the end of the frame (the menu is inside one). */
void video_apply(int option, int value) {
    if (option < 0 || option >= ROWS || value < 0 || value >= video_options[option].count) return;
    chosen[option] = value;
    changed = true;
    if (option == RENDERER) refused = false;
    if (!settled) return;
    const bool cpu = chosen[RENDERER] == 1 || refused;
    if (cpu && option <= RESOLUTION && chosen[RESOLUTION] == 3)
        rrhk_notice(rrhk_tr("8x needs the graphics card: 4x on the CPU", "8x demande la carte graphique : 4x sur le CPU"), 4000);
    else if (!cpu && (option == ANTIALIASING || option == RESOLUTION) && chosen[ANTIALIASING] == SUPERSAMPLING && chosen[RESOLUTION] == 3)
        rrhk_notice(rrhk_tr("Supersampling: nothing larger than 8x to draw", "Surechantillonnage : rien de plus grand que 8x a dessiner"), 4000);
    else if (option == PGXP_TEXTURE && value && !chosen[PGXP])
        rrhk_notice(rrhk_tr("Needs geometry precision (PGXP) On", "Demande la precision geometrique (PGXP) activee"), 4000);
    else if (cpu && (option == DITHERING || (option > RESOLUTION && option < DITHERING && value)))
        rrhk_notice(rrhk_tr("Graphics card only: no effect while the CPU draws", "Carte graphique seulement : sans effet quand le CPU dessine"), 4000);
}

static void draw_as_asked(void) {
    int wanted = 1 << chosen[RESOLUTION], widest = 0, highest = 0;
    if (rrhk_picture_limit(&widest, &highest))
        while (wanted > 1 && ((widest && VIDEO_WIDTH * wanted > widest) || (highest && VIDEO_HEIGHT * wanted > highest))) wanted /= 2;
    if (chosen[RENDERER] == 0 && !refused) {
        const int drawn_at = chosen[ANTIALIASING] == SUPERSAMPLING && wanted < 8 ? 2 * wanted : wanted;
        const int samples = chosen[ANTIALIASING] && chosen[ANTIALIASING] < SUPERSAMPLING ? 1 << chosen[ANTIALIASING] : 1;
        if ((!context || card_scale != drawn_at || card_samples != samples) && !card_open(drawn_at, samples)) refused = true;
        if (refused) rrhk_notice(rrhk_tr("No usable graphics card: the CPU draws the picture", "Pas de carte graphique utilisable : le CPU dessine l'image"), 6000);
    } else if (context) card_close();
    if (!context && wanted > SW_MAX_INTERNAL_SCALE) wanted = SW_MAX_INTERNAL_SCALE;
    /* A card too small for twice the resolution draws what it can: reduced only when it is the double. */
    reduced = context && chosen[ANTIALIASING] == SUPERSAMPLING && gr_scale() == 2 * wanted ? 2 : 1;
    scale = context ? gr_scale() / reduced : wanted;
    const int larger = context ? 1 : wanted;
    if (sw_renderer_scale() != larger) {        /* the CPU's larger copy starts from what the console holds */
        sw_renderer_set_scale(larger);
        sw_vram_transfer_in(0, 0, 1024, 512, gpu_get_vram());
    }
    if (!context && sw_renderer_scale() != wanted) scale = sw_renderer_scale();         /* no memory for it */
    rr_card_texture_filter(context ? chosen[TEXTURE_FILTER] : 0);
    gl_renderer_set_dithering(chosen[DITHERING] == 2 ? 0 : 1 + chosen[DITHERING]);
    static int precise = -1, textures = -1;
    const int geometry = context && chosen[PGXP], perspective = geometry && chosen[PGXP_TEXTURE];
    if (geometry != precise) gte_geometry_correction_set(precise = geometry);
    if (perspective != textures) gpu_texture_correction_set(textures = perspective);
}

void video_settle(void) {
    if (context && (SDL_GL_MakeCurrent(hidden, context) || unread > 2 || card_lost())) {
        fprintf(stderr, "[host] the graphics card stopped answering: %s\n", card_lost() ? "it was lost" : SDL_GetError());
        card_close();
        refused = changed = true;
        rrhk_notice(rrhk_tr("No usable graphics card: the CPU draws the picture", "Pas de carte graphique utilisable : le CPU dessine l'image"), 6000);
    }
    if (changed) draw_as_asked();
    changed = false;
    settled = true;
}

/* ---- the picture ---- */
static uint32_t first_canvas[VIDEO_WIDTH * VIDEO_HEIGHT], *canvas = first_canvas;
static size_t room = VIDEO_WIDTH * VIDEO_HEIGHT;
static int width = 320, height = 240, drawn = 1;        /* the console's own picture, and how much larger `canvas` holds it */
bool video_dark;
const uint32_t *video_pixels(void) { return canvas; }
int video_scale(void) { return scale; }
int video_pitch(void) { return width * drawn; }
int video_width(void) { return width * drawn; }
int video_height(void) { return height * drawn; }
int video_raster_height(void) { return height; }
/* The shape the picture is shown at, for its rows (Aspect ratio): what a television shows of a line is 2,800 clocks of the console, 4:3 with 240 rows (NTSC) or
 * 288 (PAL), psxr_display.h. « Uncorrected » gives a dot of the 320-dot picture the same height and width, whatever the picture's own dots. */
static double shape = 4.0 / 3.0;
static int fields = 1;                  /* 2: the rows are two fields of the same screen */
int video_display_width(void) { return (int)(shape * (height / fields) + 0.5) * fields; }
static double shape_of(const int *place) {
    enum { DOT, PAL = 5 };
    const double clocks = (double)width * place[DOT], rows = (double)height / fields;
    if (chosen[ASPECT] == 1) return clocks / 8.0 / rows;
    if (chosen[ASPECT] == 2) return 4.0 / 3.0;
    return 4.0 / 3.0 * clocks / 2800.0 * (place[PAL] && chosen[ASPECT] == 0 ? 288.0 : 240.0) / rows;
}

/* The console's own picture in the one shown, for a light gun: where it starts and its size, in the console's points. The television's edges around it (Overscan crop) are dark: no light there. */
static struct { int left, above, width, height; } own = {0, 0, 320, 240};
bool video_aim(int x, int y, double *across, double *down) {
    const double shown = video_display_width(), at = (x + 0.5) / shown * width - own.left, row = y + 0.5 - own.above;
    if (x < 0 || y < 0 || x >= shown || y >= height || at < 0 || at >= own.width || row < 0 || row >= own.height) return false;
    *across = at / own.width;
    *down = row / own.height;
    return true;
}

static bool canvas_for(size_t points) {
    if (points <= room) return true;
    uint32_t *more = malloc(points * sizeof *more);
    if (!more) return false;
    if (canvas != first_canvas) free(canvas);
    canvas = more;
    room = points;
    return true;
}
static void blacken(void) { for (size_t i = 0; i < (size_t)width * drawn * height * drawn; ++i) canvas[i] = 0xFF000000u; }

/* The console's rectangle in the larger picture, the television's edges around it black when they are shown. */
static bool larger_picture(const GpuDisplayInfo *d, int left, int above) {
    const int w = (int)d->width * scale, h = (int)d->height * scale, size = w * h, pitch = width * scale;
    if (!canvas_for((size_t)pitch * height * scale)) return false;
    drawn = scale;
    if (width != (int)d->width || height != (int)d->height) blacken();
    uint32_t *to = canvas + (size_t)above * scale * pitch + (size_t)left * scale;
    if (!context) return sw_render_display_hires(to, pitch * 4, (int)d->display_x, (int)d->display_y, (int)d->width, (int)d->height) == size;
#ifndef RR_REFERENCE
    /* The card fills the colours, reduces the picture and gives it: nothing is left to do here. */
    if (rr_card_picture(to, pitch, (int)d->display_x, (int)d->display_y, (int)d->width, (int)d->height, reduced) == size) { unread = 0; return true; }
#endif
    const bool inside = d->display_x + d->width <= 1024 && d->display_y + d->height <= 512;     /* the card's surface does not go round */
    if (reduced != 1 || gl_renderer_capture_display_hires(to, pitch * 4, (int)d->display_x, (int)d->display_y, (int)d->width, (int)d->height) != size) {
        unread += inside;
        return false;
    }
    unread = 0;
    /* The card holds a colour of 5 bits as 8 with three empty ones, 248 for white: filled as the CPU's picture fills them. */
    for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) to[(size_t)y * pitch + x] |= to[(size_t)y * pitch + x] >> 5 & 0x070707u;
    return true;
}

#ifndef RR_REFERENCE
/* A row of the console's own points, as the engine's gpu_display_pixel_argb gives them one by one: 5 bits of a colour filled to 8, and the video memory's
 * row goes round. Its PSX_SCREEN colours are left out: the kit has the looks. */
static void console_row(const uint16_t *memory, uint32_t from, uint32_t *to, uint32_t count) {
    for (uint32_t done = 0, n; done < count; done += n, from += n) {
        from &= 1023u;
        n = count - done < 1024u - from ? count - done : 1024u - from;
        for (uint32_t i = 0; i < n; ++i) {
            const uint32_t c = memory[from + i], r = c & 31u, g = c >> 5 & 31u, b = c >> 10 & 31u;
            to[done + i] = 0xFF000000u | (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2);
        }
    }
}
#endif

void video_frame(void) {
    GpuDisplayInfo d;
    gpu_get_display_info(&d);
    if ((video_dark = d.disabled || !d.width || !d.height)) { blacken(); return; }
    /* What is shown around the picture (Overscan crop): nothing, the rows a television shows, or its whole screen. A film is given with its rows already. */
    int place[7], left = 0, above = 0, w = (int)d.width, h = (int)(d.depth24 && d.screen_height ? d.screen_height : d.height);
    rr_display_place(place);
    if (chosen[CROP] == 2) { left = place[1]; w = place[2]; }
    if (chosen[CROP] && !d.depth24) {
        above = place[3];
        h = place[4] > above + h ? place[4] : above + h;
    }
    if (w > VIDEO_WIDTH || h > VIDEO_HEIGHT) return;
    width = w;
    height = h;
    drawn = 1;
    fields = h > 288 ? 2 : 1;
    shape = shape_of(place);
    own.left = left; own.above = above; own.width = (int)d.width; own.height = d.depth24 ? h : (int)d.height;
    if (d.depth24) {        /* a film: the console's own points, whatever the row */
        gpu_depth24_stage_scanout(&d, canvas, d.width, 0);
        for (int y = h - 1; w != (int)d.width && y >= 0; --y) {
            uint32_t *to = canvas + y * w;
            memmove(to + left, canvas + y * (int)d.width, d.width * sizeof *to);
            for (int x = 0; x < w; ++x) if (x < left || x >= left + (int)d.width) to[x] = 0xFF000000u;
        }
        return;
    }
    if (context || scale > 1) {
        if (larger_picture(&d, left, above)) return;
        drawn = 1;
    }
    if (w != (int)d.width || h != (int)d.height) blacken();
    for (int y = 0; y < (int)d.height; ++y) {
        uint32_t *to = canvas + (above + y) * w + left;
#ifdef RR_REFERENCE      /* the engine's own way, a point at a time */
        for (uint32_t x = 0; x < d.width; ++x) to[x] = gpu_display_pixel_argb(&d, x, (uint32_t)y) | 0xFF000000u;
#else
        console_row(gpu_get_vram() + (size_t)((d.display_y + (uint32_t)y) & 511u) * 1024u, d.display_x, to, d.width);
#endif
    }
}

void video_close(void) { card_close(); }

void video_report(FILE *f) {
    fprintf(f, "\"renderer\":\"%s\",\"card_refused\":%s,\"scale\":%d,\"drawn\":%d,", context ? "card" : "cpu", refused ? "true" : "false", scale, drawn);
}
