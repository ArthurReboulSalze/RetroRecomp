/* Audio output of the windowed loop. Queue model (the 16-bit machines): one queued device at
 * 48 kHz stereo, a priming reserve, and the pacing that keeps the picture from running ahead of
 * the sound; the machine hands over 48 kHz stereo PCM. Ring model (the NES): the machine's mono
 * PCM goes through rrhk_ring.c. Each machine's source rate and layout stay its own business. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdio.h>
#include <string.h>
#include "hostkit/hostkit_internal.h"

/* 1.7.7 (HOST_KIT D30): the factor on the sound's length while the game is locked to the display (machine_hz / refresh_hz),
 * exactly 1.0 otherwise. The queue model resamples here, the ring model in rrhk_ring.c, a machine with its own device through
 * its audio_ratio hook. */
static double audio_base = 1.0;
static RrDrcResampler queue_drc;
void rrhk_audio_set_base(RrhkRun *run, double base) {
    if (base == audio_base) return;
    audio_base = base;
    memset(&queue_drc, 0, sizeof queue_drc);
    rrhk_ring_set_base(base);
    if (run->machine->audio_ratio) run->machine->audio_ratio(base);
}
double rrhk_audio_base(void) { return audio_base; }
unsigned rrhk_audio_gaps(const RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    return m->own_audio ? m->audio_gaps ? m->audio_gaps() : 0 : m->audio_model == RRHK_AUDIO_RING ? rrhk_ring_gaps() : run->queue_gaps;
}

/* The queue device: the output the player asked for (rrhk_audio_device()), or the system default when there is none or it
 * cannot be opened. */
static SDL_AudioDeviceID open_queue_device(const SDL_AudioSpec *want, SDL_AudioSpec *have) {
    const char *name = rrhk_audio_device();
    SDL_AudioDeviceID id = name ? SDL_OpenAudioDevice(name, 0, want, have, 0) : 0;
    if (name && !id) fprintf(stderr, "[host] audio device '%s' cannot be opened: %s; using the system default\n", name, SDL_GetError());
    return id ? id : SDL_OpenAudioDevice(NULL, 0, want, have, 0);
}

void rrhk_audio_open(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    SDL_AudioSpec want = {0};
    memset(&run->have, 0, sizeof run->have);
    if (m->audio_model == RRHK_AUDIO_RING) {
        run->audio = 0;
        run->audio_playing = false;
        if (!run->video_clock_test && rrhk_ring_open(m->audio_rate, m->audio_channels, m->audio_margin_ms)) {
            if (!m->audio_enable || m->audio_enable(m->audio_rate)) { rrhk_ring_start(); run->audio = rrhk_ring_device(); }
            else rrhk_ring_close();
        }
        return;
    }
    want.freq = m->audio_rate ? (int)m->audio_rate : 48000; want.format = AUDIO_S16SYS; want.channels = 2; want.samples = 512;
    run->audio = 0;
    /* A dummy audio device's callback timer is not a calibrated 48 kHz
     * oscillator. The explicit test-only mode isolates the video deadline;
     * guest APU/DSP execution and PCM consumption still run normally. */
    if (!m->own_audio && !run->video_clock_test) run->audio = open_queue_device(&want, &run->have);
    /* One guest frame is shorter than two device callbacks. Start with a
     * frame plus one device period, so a callback at an unlucky phase does
     * not exhaust the queue before the next frame can provide its sound.
     * This is output priming only; the guest DSP buffer is unchanged. */
    run->audio_preroll = ((Uint32)(run->have.freq * m->frame_seconds) + run->have.samples) * 4;
    run->audio_playing = false;
    /* Starts at +0 ms; grows only when a period finds the queue empty. */
    memset(&run->cushion, 0, sizeof run->cushion);
}

void rrhk_audio_pause_output(RrhkRun *run) {
    run->presented = 0;        /* the time it takes (a state loaded, a restart) is no late frame to win back over a fresh reserve */
    if (run->machine->audio_model == RRHK_AUDIO_RING) { rrhk_ring_clear(); return; }
    rrhk_options_audio_reset();
    if (!run->audio) return;
    SDL_PauseAudioDevice(run->audio, 1);
    SDL_ClearQueuedAudio(run->audio);
    run->audio_playing = false;
}

/* The loop did not run the machine this time (a menu is open). */
void rrhk_audio_idle(RrhkRun *run) {
    if (run->machine->audio_model == RRHK_AUDIO_RING) rrhk_ring_clear();
    else if (run->audio_playing) rrhk_audio_pause_output(run);
}

/* The player chose another output device (decision D12), or the device went away: the sound starts again on the device now
 * asked for, from a clean reserve. The machines that own their sound device (own_audio) do it themselves through their
 * audio_reopen hook. false: no device could be opened, the game goes on without sound. */
bool rrhk_audio_reopen(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    if (m->own_audio) return m->audio_reopen ? m->audio_reopen() : false;
    if (run->video_clock_test) return false;      /* a run that tests the video clock plays no sound */
    /* The device that is open is closed, then the sound is opened as at the start: from a device that is gone (the queue closed
     * after a failed push, a ring that could not open, an unplugged output) it is the same path. */
    if (m->audio_model == RRHK_AUDIO_RING) {
        if (run->audio && rrhk_ring_reopen()) run->audio = rrhk_ring_device();
        else { run->audio = 0; rrhk_ring_close(); rrhk_audio_open(run); }
    } else {
        if (run->audio) SDL_CloseAudioDevice(run->audio);
        run->audio = 0;
        rrhk_audio_open(run);
    }
    rrhk_options_audio_reset();
    return run->audio != 0;
}

/* The device SDL gave the sound of this machine, 0 when it has none (an own_audio machine says through audio_device_id). */
SDL_AudioDeviceID rrhk_audio_device_id(const RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    if (m->own_audio) return m->audio_device_id ? m->audio_device_id() : 0;
    return m->audio_model == RRHK_AUDIO_RING ? rrhk_ring_device() : run->audio;
}

/* Bytes waiting in the device queue; 0 without a device or on the ring model. */
unsigned rrhk_audio_queued(const RrhkRun *run) {
    return run->audio && run->machine->audio_model == RRHK_AUDIO_QUEUE ? SDL_GetQueuedAudioSize(run->audio) : 0;
}

/* A silent (re-simulated) frame of a multiplayer session: its sound is taken from the machine and dropped, as at a speed that is
 * not 100 %, so the next frame's sound is not mixed with it and nothing is heard twice. */
void rrhk_audio_discard(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    int16_t pcm[4096]; size_t n;
    if (m->own_audio || !m->audio) return;
    if (m->audio_model == RRHK_AUDIO_RING) while (m->audio(pcm, 4096) > 0) {}
    else { n = m->audio(pcm, 4096); while (m->audio_chunked && n == 4096 && (n = m->audio(pcm, 4096)) > 0) {} }
}

/* The sound of the frame just run, from the machine to the device. The ring model drains the
 * machine until it has nothing more; the queue model takes one block. */
void rrhk_audio_frame(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    int16_t pcm[4096]; size_t n;
    /* The speed is not 100% (hold or max speed, decision D12) or a computer loads fast (RrhkMachine.fast_forward): the machine's
     * sound is taken and dropped, never played; the machine's own state is untouched. Handed to the device, the sound of a fast
     * load holds the loop at the machine's own speed (rrhk_audio_wait_room waits until it is played). */
    if (rrhk_audio_held() || run->fast) {
        rrhk_audio_discard(run);
        return;
    }
    if (m->audio_model == RRHK_AUDIO_RING) {
        while ((n = m->audio(pcm, 4096)) > 0)
            if (run->audio) rrhk_ring_submit(pcm, (uint32_t)n);
        return;
    }
    n = m->audio(pcm, 4096);
    if (n && run->audio) rrhk_audio_push(run, pcm, n);
    /* A machine that may hold more than one buffer of sound per frame (the X68000's batches) is asked again while it fills one. */
    while (m->audio_chunked && n == 4096 && (n = m->audio(pcm, 4096)) > 0)
        if (run->audio) rrhk_audio_push(run, pcm, n);
}

/* Preserve every produced block. If the host catches up after a scheduling
 * delay, wait for a little room before sampling inputs and running the next
 * frame instead of discarding ~17 ms of sound. SDL drains whole device
 * periods. Keep a guest frame plus one such period before starting work: a
 * fixed 20 ms threshold could lose 10.7 ms in one callback and leave too
 * little for a costly frame. */
void rrhk_audio_wait_room(RrhkRun *run) {
    run->audio_target = run->audio_preroll + rr_cushion_frames(&run->cushion, (Uint32)run->have.freq) * 4;
    /* 1.7.7: a game locked to the display is paced by the screen; its sound keeps its level by its rate instead (D30). */
    if (run->audio && run->audio_playing && !rrhk.menu && !rrhk.paused && audio_base == 1.0) {
        Uint64 until = SDL_GetTicks64() + 20;
        while (SDL_GetQueuedAudioSize(run->audio) > run->audio_target && SDL_GetTicks64() < until)
            SDL_Delay(1);
    }
}

/* `samples` int16 values (frames * 2) from the machine, through the audio filter and into the queue. */
void rrhk_audio_push(RrhkRun *run, int16_t *pcm, size_t samples) {
    /* 1.7.7 (D30): locked to the display, the block is resampled by base and the queue's distance from its target */
    static int16_t stretched[(2048 + 2048 / 20 + 8) * 2];
    if (audio_base != 1.0) {
        const double fill = (double)SDL_GetQueuedAudioSize(run->audio) / 4.0, target = (double)run->audio_target / 4.0;
        samples = 2 * rr_drc_resample(&queue_drc, pcm, samples / 2, 2, rr_drc_ratio(audio_base, fill, target), stretched,
                                      sizeof stretched / sizeof stretched[0] / 2);
        pcm = stretched;
        if (!samples) return;
    }
    rrhk_options_audio(pcm, (unsigned)(samples / 2), 2, false, run->have.freq);
    /* Only our pushes refill the queue: empty now means the device
     * ran dry since the last frame. Re-prime with a larger reserve. */
    if (run->audio_playing && !SDL_GetQueuedAudioSize(run->audio)) {
        ++run->queue_gaps;
        if (rr_cushion_gap(&run->cushion))
            run->audio_target = run->audio_preroll + rr_cushion_frames(&run->cushion, (Uint32)run->have.freq) * 4;
        SDL_PauseAudioDevice(run->audio, 1); run->audio_playing = false;
    } else if (run->audio_playing) rr_cushion_clean(&run->cushion, (Uint32)(samples / 2), (Uint32)run->have.freq);
    rr_cushion_pushed(&run->cushion);
    if (SDL_QueueAudio(run->audio, pcm, (Uint32)(samples * sizeof(int16_t))) != 0) {
        SDL_CloseAudioDevice(run->audio); run->audio = 0; run->audio_playing = false;
    } else if (!run->audio_playing && SDL_GetQueuedAudioSize(run->audio) >= run->audio_target) {
        SDL_PauseAudioDevice(run->audio, 0); run->audio_playing = true;
    }
}

/* Video and the sound device have independent clocks. Do not sleep through
 * the remaining audio reserve: recover the lead before the next guest frame
 * instead of inserting silence or making the DSP run ahead. Retain the
 * normal video deadline whenever the device queue has enough sound. */
void rrhk_audio_pace(RrhkRun *run, Uint64 now) {
    if (!run->audio || !run->audio_playing) return;
    Uint32 queued = SDL_GetQueuedAudioSize(run->audio);
    Uint64 spare = queued > run->audio_target ? queued - run->audio_target : 0;
    Uint64 audio_deadline = now + spare * run->frequency / ((Uint64)run->have.freq * 4);
    if (run->next > audio_deadline) run->next = audio_deadline;
}

void rrhk_audio_close(RrhkRun *run) {
    if (run->machine->audio_model == RRHK_AUDIO_RING) { rrhk_ring_close(); return; }
    if (run->audio && SDL_AtomicGet(&run->cushion.raises))
        fprintf(stderr, "[host] audio reserve=+%d ms (raised %d times); physical latency unmeasured\n",
            rr_cushion_ms(&run->cushion), SDL_AtomicGet(&run->cushion.raises));
    if (run->audio) SDL_CloseAudioDevice(run->audio);
}
