/* The sound of a game whose frames are sometimes late, on the made-up PC of tools/hostkit_made_up_pc.h (tools/hostkit_late_frames_selftest.py).
 *
 *   late_frames <queue|ring|own> <a screen of the made-up PC> <screen Hz> <machine Hz> <pattern> <seconds>
 *
 * The machine makes the sound of each frame, every sample of it the frame's number, and each frame takes the time its pattern says. What the
 * sound device plays is read back: the silences a player hears (their count and length), and how long each sample waited between the end of
 * its frame and its place in the device's period (the delay of the kit's own reserve: no figure of a sound card, never a latency). One line
 * of JSON. « own »: the ring of the machines with their own device (native/audio_output.inc, the Z80 ones), whose rate conversion keeps no
 * number: the delay is then what waits in the ring. No visible window, no sound. Original RetroRecomp code: MIT. */
#include "../hostkit_made_up_pc.h"
static SDL_AudioDeviceID audio_device;
#include "audio_output.inc"

#define DRAWING 2500u
static double machine_hz, began, seconds;
static unsigned frames, rate, owed_samples, pictures;
static double made[1 << 15];        /* when each frame ended */
static double carried;
static unsigned switched_before, restarts;
static const char *pattern;

/* What a frame takes, drawing included, in ms at 60 Hz (as long at another rate as its share of a frame there). */
static double takes(unsigned n) {
    static uint32_t dice = 20261228;
    dice ^= dice << 13; dice ^= dice >> 17; dice ^= dice << 5;
    const double any = (double)(dice % 1000u) / 1000.0;
    if (!strcmp(pattern, "never")) return 5.0 + 9.0 * any;                      /* never late */
    if (!strcmp(pattern, "hiccup") || !strcmp(pattern, "restart")) return 8.0;  /* on time; the sound card, or a restart, is what happens */
    if (!strcmp(pattern, "rare")) return n % 60 == 7 ? 20.0 : 8.0;              /* a little late, once a second */
    if (!strcmp(pattern, "thirty")) return n % 2 ? 18.0 : 4.0;                  /* a game that draws every other frame */
    if (!strcmp(pattern, "once")) return n == 300 ? 55.0 : 9.0;
    if (!strcmp(pattern, "single")) return n % 30 == 7 ? 25.0 : 8.0;            /* one frame in thirty */
    if (!strcmp(pattern, "alternate")) return n % 2 ? 21.0 : 10.0;              /* the work of two frames in one of the two (Saturn) */
    if (!strcmp(pattern, "burst")) return n % 90 < 3 ? 24.0 : 10.0;             /* three in a row */
    if (!strcmp(pattern, "long")) return n % 240 == 9 ? 55.0 : 9.0;             /* a rare one of more than three frames */
    if (!strcmp(pattern, "loaded")) return 8.0 + 13.0 * any;                    /* 14.5 on average, one in three late */
    return 18.0;                                                                /* "slow": the average itself is too long */
}
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p1; (void)p2;
    if (machine.own_audio && !frames) host_audio_init(rate);
    if (frames == 300 && !strcmp(pattern, "hiccup")) sound.next -= 8e6 * sound.spec.samples / sound.spec.freq;     /* eight periods taken at once */
    if (frames == 300 && !strcmp(pattern, "restart")) {
        SDL_Event key; SDL_zero(key);
        key.type = SDL_KEYDOWN; key.key.state = SDL_PRESSED; key.key.keysym.scancode = SDL_SCANCODE_F1; key.key.keysym.mod = KMOD_LSHIFT;
        SDL_PushEvent(&key);
    }
    if (++frames == 2) { rrhk_sync.active = rrhk_sync.remeasure = true; rrhk_sync.mode = RRHK_SYNC_AUTO; }
    if (frames == 60) { began = (double)clock_us; switched_before = vsync_switches; }      /* the first second is the start's */
    pass((Uint64)((takes(frames) * 60.0 / machine_hz) * 1000.0) - DRAWING);
    made[frames % (sizeof made / sizeof made[0])] = (double)clock_us;
    carried += rate / machine_hz;
    owed_samples = (unsigned)carried; carried -= owed_samples;
    if (machine.own_audio) {
        static int16_t block[2 * 2048];
        for (unsigned i = 0; i < 2 * owed_samples; ++i) block[i] = 8000;
        host_audio_submit(block, owed_samples);
    }
    if (began > 0.0 && (double)clock_us - began >= seconds * 1e6) leave();
    return true;
}
static size_t audio(int16_t *pcm, size_t capacity) {
    unsigned n = owed_samples;
    const bool queue = machine.audio_model == RRHK_AUDIO_QUEUE;      /* the queue counts samples, the ring stereo frames */
    n = SDL_min(n, (unsigned)(queue ? capacity / 2 : capacity)); owed_samples -= n;
    for (unsigned i = 0; i < 2 * n; ++i) pcm[i] = (int16_t)(frames + 1000);
    return queue ? 2 * n : n;
}
static void restarted(void) { if (frames >= 300) { ++restarts; pass(45000); } }      /* as long as a quick state may take */
static void presented(Uint64 shown) { (void)shown; if (began > 0.0) ++pictures; }

static unsigned gaps, late_gaps;
static double silence, waited, most;
static unsigned long long heard;
static bool silent;
static void played_period(const int16_t *pcm, unsigned count, double at) {
    if (began <= 0.0 || at < began) return;
    for (unsigned i = 0; i < count; ++i) {
        const int value = pcm[2 * i];
        if (value && machine.own_audio) {
            waited += 1e6 * rr_audio.fill / sound.spec.freq; ++heard; silent = false;
        } else if (value) {
            const double wait = at - made[(unsigned)(value - 1000) % (sizeof made / sizeof made[0])];
            waited += wait; if (wait > most) most = wait;
            ++heard; silent = false;
        } else {
            silence += 1e3 / sound.spec.freq;
            if (!silent) { ++gaps; if (at - began > seconds * 5e5) ++late_gaps; }
            silent = true;
        }
    }
}

int main(int argc, char **argv) {
    if (argc < 7) return 2;
    SDL_SetMainReady();
    drawing_us = DRAWING; machine.reset = restarted;
    machine.audio_model = strcmp(argv[1], "ring") ? RRHK_AUDIO_QUEUE : RRHK_AUDIO_RING;
    machine.own_audio = !strcmp(argv[1], "own");
    if (machine.own_audio) { machine.audio_ratio = host_audio_ratio; machine.audio_gaps = host_audio_gaps; }
    machine.audio_rate = rate = strcmp(argv[1], "ring") ? 48000 : 44100; machine.audio_channels = 2;
    if (!screen_is(argv[2])) return 2;
    screen_hz = atoi(argv[3]);
    machine_hz = SDL_atof(argv[4]); machine.frame_seconds = 1.0 / machine_hz;
    pattern = argv[5]; seconds = SDL_atof(argv[6]);
    const int code = rrhk_main(&machine, "Late frames", 1);
    const double played = ((double)clock_us - began) / 1e6;
    printf("{\"code\":%d,\"locked\":%s,\"late\":%llu,\"switches\":%u,\"fps\":%.3f,\"gaps\":%u,\"late_gaps\":%u,\"silence_ms\":%.1f,\"delay_ms\":%.1f,\"most_ms\":%.1f,\"trimmed_ms\":%.1f,\"restarts\":%u}\n", code,
           rrhk_sync.lock ? "true" : "false", (unsigned long long)rrhk_sync.late, vsync_switches - switched_before, pictures / played, gaps, late_gaps, silence, heard ? waited / (double)heard / 1000.0 : 0.0, most / 1000.0,
           machine.own_audio ? 1e3 * (double)rr_audio.dropped / 48000.0 : 0.0, restarts);
    return code;
}
