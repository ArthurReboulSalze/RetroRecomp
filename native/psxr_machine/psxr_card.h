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

/* A context was opened: what the last one held went with it. */
void rr_card_opened(void) { rr_card_program = rr_card_vao = rr_card_fbo = rr_card_texture = 0; rr_card_width = rr_card_height = 0; }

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
#endif
