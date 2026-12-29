/* The picture the graphics card drew, given to our window: PSXRecomp's gpu_gl_renderer.c includes this at its end (retrorecomp/psxr_engine.py, FIXES), so it
 * sees that file's surfaces and OpenGL functions. Original RetroRecomp code; as a part of that file it is under the engine's terms (licenses/psxrecomp.md).
 *
 * The engine's own way (gl_renderer_capture_display_hires) reads every point the card drew, and the CPU then fills the colours. Here the card does both
 * jobs before anything is read: it fills the console's 5 bits of a colour to 8, and with Supersampling it reduces the picture by two, each point the rounded
 * mean of four. A picture drawn at 8x and shown at 4x then costs the reading of 4x. tools/psxr_card_selftest.py compares both with the CPU's arithmetic. */
#ifndef PSXR_CARD_H
#define PSXR_CARD_H
static GLuint rr_card_program, rr_card_vao, rr_card_fbo, rr_card_texture;
static GLint rr_card_from, rr_card_by;
static int rr_card_width, rr_card_height;

static GLuint rr_card_single;           /* MSAA: the engine's own surface, given one colour a point when somebody reads it */
static GLint rr_card_corner = -1;

/* A context was opened: what the last one held went with it. */
void rr_card_opened(void) {
    rr_card_program = rr_card_vao = rr_card_fbo = rr_card_texture = rr_card_single = 0;
    rr_card_width = rr_card_height = 0;
    rr_card_samples = 0;
}

/* MSAA, asked right after the context was opened. The surface the engine draws in (s_hr_fbo) is given several samples a point, colour, mask bit and stencil:
 * every draw, blending and mask test of its own then happens sample by sample, with nothing changed in it. Two things alone read a drawn surface through its
 * texture, the copy the console's textures are taken from (pack_flush) and our picture, and both have the part they need resolved first; the engine's copies
 * between surfaces are resolved by OpenGL itself. The engine moves everything by half a point so that a point's middle tells whether it is drawn; with
 * samples that would leave half a column at each side of a sprite, so the shift goes, and the shader keeps taking the texel of the point's corner.
 * How many samples it got: fewer than asked when the card has not the memory, 1 when none. */
int rr_card_multisample(int samples) {
    void (APIENTRY *storage)(GLenum, GLsizei, GLenum, GLsizei, GLsizei) = NULL;
    *(void **)&storage = SDL_GL_GetProcAddress("glRenderbufferStorageMultisample");
    GLint most = 0;
    glGetIntegerv(0x8D57 /* MAX_SAMPLES */, &most);
    if (samples > most) samples = most;
    if (!s_raster_ok || s_hiw || !storage) samples = 1;
    flush_flat_batch();
    flush_tex_batch();
    for (; samples > 1; samples /= 2) {
        GLuint fbo = 0, part[2] = {0, 0};
        const int width = VRAM_W * s_hr_scale, height = VRAM_H * s_hr_scale;
        while (glGetError() != GL_NO_ERROR) {}
        p_glGenRenderbuffers(2, part);
        p_glBindRenderbuffer(PSXGL_RENDERBUFFER, part[0]);
        storage(PSXGL_RENDERBUFFER, samples, GL_RGBA8, width, height);
        p_glBindRenderbuffer(PSXGL_RENDERBUFFER, part[1]);
        storage(PSXGL_RENDERBUFFER, samples, PSXGL_DEPTH24_STENCIL8, width, height);
        p_glBindRenderbuffer(PSXGL_RENDERBUFFER, 0);
        const int stored = glGetError() == GL_NO_ERROR;
        p_glGenFramebuffers(1, &fbo);
        p_glBindFramebuffer(PSXGL_FRAMEBUFFER, fbo);
        p_glFramebufferRenderbuffer(PSXGL_FRAMEBUFFER, PSXGL_COLOR_ATTACHMENT0, PSXGL_RENDERBUFFER, part[0]);
        p_glFramebufferRenderbuffer(PSXGL_FRAMEBUFFER, PSXGL_DEPTH_STENCIL_ATTACHMENT, PSXGL_RENDERBUFFER, part[1]);
        if (stored && p_glCheckFramebufferStatus(PSXGL_FRAMEBUFFER) == PSXGL_FRAMEBUFFER_COMPLETE) {
            glDisable(GL_SCISSOR_TEST);
            glClearColor(0, 0, 0, 0);
            glClearStencil(0);
            glStencilMask(0xFF);
            glClear(GL_COLOR_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);       /* as the engine cleared its own: the whole memory is waiting to be sent */
            glFinish();
            if (glGetError() == GL_NO_ERROR) {          /* asked again: a driver may look for the memory at the first drawing only */
                p_glBindFramebuffer(PSXGL_FRAMEBUFFER, 0);
                rr_card_single = s_hr_fbo;
                s_hr_fbo = fbo;
                break;
            }
        }
        p_glBindFramebuffer(PSXGL_FRAMEBUFFER, 0);
        p_glDeleteFramebuffers(1, &fbo);
        p_glDeleteRenderbuffers(2, part);
    }
    if (samples < 1) samples = 1;
    rr_card_samples = samples;
    if (samples > 1) {
        const float corner = 0.5f - (float)s_hr_scale / 64.0f;         /* the engine's shift, in the card's points */
        s_shift_hr = 0.0f;
        p_glUseProgram(s_geo_prog);
        p_glUniform1f(s_geo_uShift, 0.0f);
        p_glUseProgram(s_blit_prog);
        p_glUniform1f(p_glGetUniformLocation(s_blit_prog, "u_shift"), 0.0f);
        p_glUseProgram(s_tex_prog);
        p_glUniform1f(s_tex_uShift, 0.0f);
        rr_card_corner = p_glGetUniformLocation(s_tex_prog, "u_corner");
        p_glUniform1f(rr_card_corner, corner);
        p_glUseProgram(0);
    }
    return samples;
}

/* One colour a point, the mean of its samples, for a rectangle of the console's. */
static void rr_card_resolve(int x, int y, int w, int h) {
    const int s = s_hr_scale;
    p_glBindFramebuffer(PSXGL_READ_FRAMEBUFFER, s_hr_fbo);
    p_glBindFramebuffer(PSXGL_DRAW_FRAMEBUFFER, rr_card_single);
    glDisable(GL_SCISSOR_TEST);
    p_glBlitFramebuffer(x * s, y * s, (x + w) * s, (y + h) * s, x * s, y * s, (x + w) * s, (y + h) * s, GL_COLOR_BUFFER_BIT, GL_NEAREST);
}

/* At the console's own size the engine draws a line as OpenGL's line: as without samples, else it is half as bright and twice as wide. */
static void rr_card_line(int on) {
    if (on) glDisable(0x809D /* MULTISAMPLE */); else glEnable(0x809D);
    p_glUniform1f(s_geo_uShift, on ? 0.5f - 1.0f / 64.0f : 0.0f);
}

/* 0 the console's nearest texel, 1 the engine's bilinear, 2 the 3-point filter: the branch we add to the engine's shader (psxr_engine.THREE_POINT). */
void rr_card_texture_filter(int mode) {
    glb_set_texture_filter(mode != 0);
    if (mode == 2) s_tex_filter = 4;
}

static int rr_card_ready(int width, int height) {
    if (!rr_card_program) {
        rr_card_program = build_program(
            "#version 330 core\n"
            "void main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }\n",
            "#version 330 core\n"
            "uniform sampler2D u_drawn; uniform ivec2 u_from; uniform int u_by; out vec4 o;\n"
            "uvec3 filled(ivec2 at) { uvec3 c = uvec3(texelFetch(u_drawn, at, 0).rgb * 255.0 + 0.5); return c | c >> 5u; }\n"
            "void main() {\n"
            "  ivec2 at = u_from + ivec2(gl_FragCoord.xy) * u_by;\n"
            "  uvec3 c = filled(at);\n"
            "  if (u_by == 2) c = (c + filled(at + ivec2(1, 0)) + filled(at + ivec2(0, 1)) + filled(at + ivec2(1, 1)) + 2u) >> 2u;\n"
            "  o = vec4(vec3(c) / 255.0, 1.0);\n"
            "}\n");
        if (!rr_card_program) return 0;
        rr_card_from = p_glGetUniformLocation(rr_card_program, "u_from");
        rr_card_by = p_glGetUniformLocation(rr_card_program, "u_by");
        p_glGenVertexArrays(1, &rr_card_vao);
        p_glGenFramebuffers(1, &rr_card_fbo);
        glGenTextures(1, &rr_card_texture);
    }
    if (width > rr_card_width || height > rr_card_height) {
        if (rr_card_width > width) width = rr_card_width;
        if (rr_card_height > height) height = rr_card_height;
        glBindTexture(GL_TEXTURE_2D, rr_card_texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, height, 0, GL_BGRA, GL_UNSIGNED_BYTE, NULL);
        p_glBindFramebuffer(PSXGL_FRAMEBUFFER, rr_card_fbo);
        p_glFramebufferTexture2D(PSXGL_FRAMEBUFFER, PSXGL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, rr_card_texture, 0);
        if (p_glCheckFramebufferStatus(PSXGL_FRAMEBUFFER) != PSXGL_FRAMEBUFFER_COMPLETE) { rr_card_width = rr_card_height = 0; return 0; }
        rr_card_width = width;
        rr_card_height = height;
    }
    return 1;
}

/* The console's rectangle as the card drew it, `by` 1, or reduced by two, `by` 2 (the card draws at an even scale then), in `out`, rows of `pitch` points.
 * How many points were written: 0 when the card's surface has not that rectangle. */
int rr_card_picture(uint32_t *out, int pitch, int x, int y, int w, int h, int by) {
    static const GLenum switches[] = {GL_BLEND, GL_SCISSOR_TEST, GL_DEPTH_TEST, GL_STENCIL_TEST, GL_CULL_FACE, 0x8DB9 /* FRAMEBUFFER_SRGB */};
    const int scale = s_out_scale, width = w * scale / by, height = h * scale / by;
    depth24_upload_policy();
    if (!s_raster_ok || s_depth24_skip_up || s_hiw || !s_hr_tex || !out || w <= 0 || h <= 0 || pitch < width || (by == 2 && scale % 2) ||
        x < 0 || y < 0 || x + w > VRAM_W || y + h > VRAM_H) return 0;
    flush_flat_batch();
    flush_tex_batch();
    flush_cpu_upload();
    GLint program, vao, drawing, reading, active, texture, view[4], pack, row, align;
    GLboolean mask[4], on[sizeof switches / sizeof *switches];
    glGetIntegerv(0x8B8D /* CURRENT_PROGRAM */, &program);
    glGetIntegerv(0x85B5 /* VERTEX_ARRAY_BINDING */, &vao);
    glGetIntegerv(0x8CA6 /* DRAW_FRAMEBUFFER_BINDING */, &drawing);
    glGetIntegerv(0x8CAA /* READ_FRAMEBUFFER_BINDING */, &reading);
    glGetIntegerv(0x84E0 /* ACTIVE_TEXTURE */, &active);
    glGetIntegerv(GL_VIEWPORT, view);
    glGetBooleanv(GL_COLOR_WRITEMASK, mask);
    glGetIntegerv(0x88ED /* PIXEL_PACK_BUFFER_BINDING */, &pack);
    glGetIntegerv(PSXGL_PACK_ROW_LENGTH, &row);
    glGetIntegerv(GL_PACK_ALIGNMENT, &align);
    for (size_t i = 0; i < sizeof switches / sizeof *switches; ++i) if ((on[i] = glIsEnabled(switches[i]))) glDisable(switches[i]);
    if (rr_card_samples > 1) rr_card_resolve(x, y, w, h);
    p_glActiveTexture(PSXGL_TEXTURE0);
    glGetIntegerv(GL_TEXTURE_BINDING_2D, &texture);
    const int ready = rr_card_ready(width, height);
    if (ready) {
        p_glBindFramebuffer(PSXGL_FRAMEBUFFER, rr_card_fbo);
        glViewport(0, 0, width, height);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        p_glUseProgram(rr_card_program);        /* its sampler is unit 0, as a new program's are */
        p_glUniform2i(rr_card_from, x * scale, y * scale);
        p_glUniform1i(rr_card_by, by);
        glBindTexture(GL_TEXTURE_2D, s_hr_tex);
        p_glBindVertexArray(rr_card_vao);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        p_glBindBuffer(0x88EB /* PIXEL_PACK_BUFFER */, 0);
        glPixelStorei(PSXGL_PACK_ROW_LENGTH, pitch);
        glPixelStorei(GL_PACK_ALIGNMENT, 4);
        glReadPixels(0, 0, width, height, GL_BGRA, GL_UNSIGNED_BYTE, out);
    }
    glPixelStorei(PSXGL_PACK_ROW_LENGTH, row);
    glPixelStorei(GL_PACK_ALIGNMENT, align);
    p_glBindBuffer(0x88EB, (GLuint)pack);
    glBindTexture(GL_TEXTURE_2D, (GLuint)texture);
    p_glActiveTexture((GLenum)active);
    p_glBindVertexArray((GLuint)vao);
    p_glUseProgram((GLuint)program);
    glColorMask(mask[0], mask[1], mask[2], mask[3]);
    glViewport(view[0], view[1], view[2], view[3]);
    p_glBindFramebuffer(PSXGL_DRAW_FRAMEBUFFER, (GLuint)drawing);
    p_glBindFramebuffer(PSXGL_READ_FRAMEBUFFER, (GLuint)reading);
    for (size_t i = 0; i < sizeof switches / sizeof *switches; ++i) if (on[i]) glEnable(switches[i]);
    return ready ? width * height : 0;
}

/* A straight textured quad that PGXP knows the four corners of: the engine then leaves its rectangle for two triangles, on the card and in the console's memory
 * too, where a few points take another texel. A game may read them back, and two players may not have the same choice. The CPU is given the rectangle it
 * draws without PGXP (gpu.c, gp0_exec_textured_quad), and the `triangles` that follow are the card's alone. */
void rr_quad_for_cpu(const int32_t vx[4], const int32_t vy[4], const int u[4], const int v[4], uint16_t cx, uint16_t cy, uint16_t page, int triangles) {
    const int right = vx[0] < vx[1] ? 1 : 0, low = vy[0] < vy[2] ? 2 : 0;       /* the corners at the right and at the bottom */
    const int x = vx[!right], y = vy[2 - low], w = vx[right] - x, h = vy[low] - y;
    if (w <= 0 || h <= 0 || !cpu_raster_required()) return;
    if (u[right] - u[!right] == w && v[low] - v[2 - low] == h) sw_draw_textured_rect(x, y, w, h, u[!right], v[2 - low], cx, cy, page);
    else sw_draw_textured_rect_scaled(x, y, w, h, u[!right], v[2 - low], u[right], v[low], cx, cy, page);
    rr_cpu_drawn = triangles;
}
#endif
