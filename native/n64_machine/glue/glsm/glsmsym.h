/* Retro-Recomp Nintendo 64: what libretro.c names of libretro's OpenGL state machine, without OpenGL. SPDX-License-Identifier: MIT
 *
 * The header of the same name in libretro-common includes <GL/gl.h>, which Retro-Anvil's Linux kit does not hold and which nothing here
 * needs: the picture is ParaLLEl-RDP's (Vulkan), glsm_ctl() is an empty function (n64_stubs.c) and libretro.c calls no OpenGL. It fills one
 * structure for a renderer that is not compiled: written from those uses, with the same fields in the same order, so that libretro.c gives the
 * same object. The commands are libretro-common's own (glsm_state_ctl.h, MIT). */
#ifndef RR_N64_GLSMSYM_H
#define RR_N64_GLSMSYM_H
#include "boolean.h"
#include "libretro.h"
#include "glsm/glsm_state_ctl.h"

typedef struct {
    bool (*framebuffer_lock)(void *);
    bool (*imm_vbo_draw)(void *);
    bool (*imm_vbo_disable)(void *);
    retro_hw_context_reset_t context_reset, context_destroy;
    retro_environment_t environ_cb;
    bool stencil;
    unsigned major, minor;
    enum retro_hw_context_type context_type;
} glsm_ctx_params_t;
#endif
