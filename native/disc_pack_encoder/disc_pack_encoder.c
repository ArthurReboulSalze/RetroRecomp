/* The converter's helper for a game's disc pack: the FLAC frames of CD audio and the sectors whose headers and parity can be made again (Retro-Recomp's own code, MIT, around libFLAC, BSD-3-Clause). Nothing of it goes into
 * a game: a game decodes with dr_flac (native/disc_pack_sound.c). See retrorecomp/disc_encoder.py.
 *
 *     disc_pack_encoder
 *
 * It writes the line "RRFLAC 1 <libFLAC's version>", then answers requests from its input: a little-endian 32-bit number of bytes (a multiple of 4, 64 to 18,816),
 * then that many bytes of 16-bit little-endian stereo. With the number's bit 31 set, a 32-bit sector number follows and the bytes are raw Mode 1 sectors from that one: the answer's
 * length is 0 when any of them is not what rr_disc_pack_mode1 makes from its data, or the data of all of them follows. For CD audio, the answer is a little-endian 32-bit length, then one FLAC frame of that length, alone: no marker and no
 * STREAMINFO, which the reader makes again from what it knows. The encoder decodes the frame and compares it before it answers (libFLAC's verification). Any
 * error, or the end of the input, ends the program. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <FLAC/stream_encoder.h>

#include "disc_pack.h"

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

/* A frame must not depend on the system that makes it, and libm's answers do (Windows and glibc differ in the last bit). libFLAC calls two of its functions whose
 * results can differ, cosf (its windows) and log (its estimate of an order): the linker takes these instead, made of +, -, *, / and frexp alone, which give the
 * same bits everywhere. A small inaccuracy could only cost a few bytes: every frame is decoded and compared. */
float cosf(float x);
double log(double x);
double frexp(double x, int *exponent);

float cosf(float x)
{
    const double turn = 6.283185307179586;
    double r = x;
    while (r > turn / 2) r -= turn;             /* the windows stay within 0 and four turns */
    while (r < -turn / 2) r += turn;
    const double square = r * r;
    double term = 1, sum = 1;
    for (int n = 1; n <= 16; n++) {
        term *= -square / ((2 * n - 1) * (2 * n));
        sum += term;
    }
    return (float)sum;
}

double log(double x)                            /* x > 0 and finite, as libFLAC asks it */
{
    int exponent;
    double m = frexp(x, &exponent);             /* exact: 0.5 <= m < 1 */
    if (m < 0.7071067811865476) { m *= 2; exponent--; }
    const double t = (m - 1) / (m + 1), square = t * t;
    double power = t, sum = 0;
    for (int k = 1; k < 30; k += 2) {
        sum += power / k;
        power *= square;
    }
    return 2 * sum + exponent * 0.6931471805599453;
}

enum { MOST = 8 * 2352 };
static uint8_t in[MOST], out[4 * MOST];
static FLAC__int32 samples[MOST / 2];
static uint32_t held;

static FLAC__StreamEncoderWriteStatus keep(const FLAC__StreamEncoder *encoder, const FLAC__byte data[], size_t bytes, uint32_t count, uint32_t frame, void *user)
{
    (void)encoder; (void)frame; (void)user;
    if (!count) return FLAC__STREAM_ENCODER_WRITE_STATUS_OK;            /* the marker and the metadata */
    if (bytes > sizeof out - held) return FLAC__STREAM_ENCODER_WRITE_STATUS_FATAL_ERROR;
    memcpy(out + held, data, bytes);
    held += (uint32_t)bytes;
    return FLAC__STREAM_ENCODER_WRITE_STATUS_OK;
}

static int encode(uint32_t bytes)
{
    const uint32_t count = bytes / 4;
    for (uint32_t n = 0; n < 2 * count; n++) samples[n] = (int16_t)(in[2 * n] | in[2 * n + 1] << 8);
    FLAC__StreamEncoder *e = FLAC__stream_encoder_new();
    if (!e) return 0;
    held = 0;
    /* The level first: it sets every other choice of the search. One frame a block, longer than the "streamable subset" allows. */
    const int good = FLAC__stream_encoder_set_compression_level(e, 8) && FLAC__stream_encoder_set_streamable_subset(e, 0) && FLAC__stream_encoder_set_blocksize(e, count)
        && FLAC__stream_encoder_set_channels(e, 2) && FLAC__stream_encoder_set_bits_per_sample(e, 16) && FLAC__stream_encoder_set_sample_rate(e, 44100)
        && FLAC__stream_encoder_set_verify(e, 1)
        && FLAC__stream_encoder_init_stream(e, keep, NULL, NULL, NULL, NULL) == FLAC__STREAM_ENCODER_INIT_STATUS_OK
        && FLAC__stream_encoder_process_interleaved(e, samples, count) && FLAC__stream_encoder_finish(e);
    FLAC__stream_encoder_delete(e);
    return good && held;
}

static int data_of(uint32_t bytes, int32_t sector)
{
    held = 0;
    if (bytes % 2352) return 0;
    for (uint32_t n = 0; n < bytes / 2352; n++) {
        uint8_t made[2352];
        memcpy(made, in + 2352 * n, sizeof made);
        rr_disc_pack_mode1(made, sector + (int32_t)n);
        if (memcmp(made, in + 2352 * n, sizeof made)) { held = 0; return 1; }
        memcpy(out + held, made + 16, 2048);
        held += 2048;
    }
    return 1;
}

static uint32_t number_at(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

int main(void)
{
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    printf("RRFLAC 1 %s\n", FLAC__VERSION_STRING);
    fflush(stdout);
    uint8_t word[4];
    while (fread(word, 1, 4, stdin) == 4) {
        const uint32_t bytes = number_at(word) & 0x7fffffff, data = number_at(word) >> 31;
        uint8_t place[4];
        if (data && fread(place, 1, 4, stdin) != 4) return 1;
        if (bytes < 64 || bytes > MOST || bytes % 4 || fread(in, 1, bytes, stdin) != bytes) return 1;
        if (!(data ? data_of(bytes, (int32_t)number_at(place)) : encode(bytes))) return 1;
        for (int n = 0; n < 4; n++) word[n] = (uint8_t)(held >> 8 * n);
        if (fwrite(word, 1, 4, stdout) != 4 || fwrite(out, 1, held, stdout) != held || fflush(stdout)) return 1;
    }
    return 0;
}
