// The CDTV's drive (see cr511.h). Original Retro-Recomp code, MIT; the commands from MAME's cr511b.cpp (Dirk Best, BSD-3-Clause).
#include "cr511.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

namespace rr_cdtv {

using rr_cd32::CdSound;

static uint32_t big(const uint8_t *from) { return (uint32_t)from[0] << 16 | (uint32_t)from[1] << 8 | from[2]; }
static void put(uint8_t *to, uint32_t value) { for (int i = 0; i < 4; i++) to[i] = (uint8_t)(value >> (24 - 8 * i)); }
// Minutes, seconds and frames in three bytes, in binary: a place on the disc (its first sector is 00:02:00), or a length.
static uint32_t minutes(int32_t frames) { return (uint32_t)(frames / 4500) << 16 | (uint32_t)(frames / 75 % 60) << 8 | (uint32_t)(frames % 75); }
static int32_t sector_of(uint32_t msf) { return (int32_t)((msf >> 16) * 4500 + (msf >> 8 & 0xFF) * 75 + (msf & 0xFF)) - 150; }

int32_t Cr511::start_of(int track) const { return track > last_track() ? disc->sectors() : disc->tracks()[(size_t)(track - 1)].start; }

void Cr511::reset(int64_t now) {
    received = answer_length = answer_index = data_at = data_size = 0;
    left = 0;
    answer_at = tick_at = sector_at = NEVER;
    stop_play();
    play_state = 0x15;
    told = answering = ticked = false;
    sector_size = 2048;
    status = READY;
    if (disc) change(status | MEDIA, now);
}

void Cr511::mount(Disc *next, int64_t now) {
    disc = next;
    left = data_at = data_size = 0;
    sector_at = NEVER;
    stop_play();
    last_sector = 0;
    change(disc ? READY | MEDIA : READY, now);
}

void Cr511::change(uint8_t next, int64_t now) {
    if (next == status) return;
    // The sectors go by while the disc turns, read or not.
    if ((next ^ status) & MOTOR) tick_at = next & MOTOR ? now + second / 75 : NEVER;
    status = next;
    told = true;
}

void Cr511::stop_play() {
    sound_at = still_at = NEVER;
    paused = sounding = false;
    status &= (uint8_t)~PLAYING;
    sound.stop();
}

int64_t Cr511::after(int32_t from, int64_t now) const {
    return now + line + rr_cd32::travel(std::abs(from - last_sector), 75) * (second / 75);
}

void Cr511::advance(int64_t now) {
    sound.run(now, paused, loudness);                   // what was played until now, before a sector changes it
    if (answer_at <= now) { answer_at = NEVER; answering = true; }
    if (tick_at <= now) { tick_at += second / 75; ticked = true; }
    if (sector_at <= now) sector_due(now);
    if (sound_at <= now) sound_due(now);
    if (still_at <= now && !told) {                     // the end of a stop, once the console has read its beginning: a late reader would be told once
        still_at = NEVER;
        change(status & (uint8_t)~(PLAYING | (turning ? 0 : MOTOR)), now);
    }
}

void Cr511::sector_due(int64_t now) {
    if (data_ready()) return;                           // the console has not taken the last one: the drive waits for it
    if (!disc || !disc->holds(sector, false) || !disc->read(sector, data.data())) {
        sector_at = NEVER;
        left = 0;
        error = 0x04;
        change(status | FAILED, now);
        return;
    }
    if (sector_size != Disc::RAW) std::memmove(data.data(), data.data() + (sector_size == 2340 ? 12 : 16), (size_t)sector_size);
    data_at = 0;
    data_size = sector_size;
    last_sector = sector++;
    sector_at = --left > 0 ? sector_at + second / 75 : NEVER;
    if (sector_at < now) sector_at = now;               // after a wait, no sector comes sooner than the disc can bring it
}

void Cr511::sound_due(int64_t now) {
    if (paused) { sound_at = now + line; return; }
    if (sound_sector >= sound_end || !disc->read(sound_sector, music.data())) {
        sound_at = NEVER;                               // the last samples are still on their way
        sounding = false;
        play_state = 0x13;
        change(status & (uint8_t)~PLAYING, now);
        return;
    }
    if (!disc->holds(sound_sector, true)) music.fill(0);        // data is never heard
    sound.load(music.data());
    sounding = true;
    last_sector = sound_sector++;
    sound_at += second / 75;
}

void Cr511::select(bool enable, bool cmd) {
    // Three commands are taken as soon as the line lets go of them, without the six bytes they do not use.
    const bool ended = commanding && enabled && !(enable && cmd);
    enabled = enable;
    commanding = cmd;
    if (ended && received == 1 && (command[0] == 0x00 || command[0] == 0x82 || command[0] == 0x83)) execute(0);
}

uint8_t Cr511::read(int64_t now) {
    if (!enabled) return 0xFF;
    if (!commanding) return data_ready() ? data[(size_t)data_at++] : 0xFF;
    if (!answering) return 0xFF;
    const uint8_t value = answer[(size_t)answer_index++];
    answering = false;
    if (answer_index < answer_length) answer_at = now + 1;      // the next one, seen at the next line
    return value;
}

void Cr511::write(uint8_t value, int64_t now) {
    if (!enabled || !commanding) return;
    if (!received) command.fill(0);
    command[(size_t)received++] = value;
    if (received == (command[0] == 0x81 ? 1 : 7)) execute(now);
}

void Cr511::answer_with(int length, int64_t now) {
    answer_length = length;
    answer_index = 0;
    answering = false;
    answer_at = length ? now + 4 * line : NEVER;
    if (length && trace) trace(trace_self, true, answer.data(), length);
}

void Cr511::play(int32_t from, int32_t to, int64_t now) {
    left = data_at = data_size = 0;
    sector_at = NEVER;
    if (!from && !to) {
        // A stop is told twice: at once, done and still playing, then without the play once the disc is still. cdtv.device (35.9) needs both: its CD_STOPPLAY no longer minds the end of the play, and
        // only a status that still plays makes it mind again. Told once, the end is missed, the CD_PLAY it stops is never given back, and every read of the disc after it waits for ever
        // (Defender of the Crown II, once its music has faded). How long the disc takes is not known: a sector's time.
        const bool playing = status & PLAYING;
        stop_play();
        play_state = 0x15;
        if (playing) {
            still_at = now + second / 75;
            turning = false;
            change(status | PLAYING | DONE, now);
            told = true;
        } else change(status & (uint8_t)~MOTOR, now);
        return;
    }
    if (from < 0) from = 0;
    if (!disc || from >= to || from >= disc->sectors()) { error = 0x05; change(status | FAILED, now); return; }
    stop_play();
    sound_sector = from;
    sound_end = std::min(to, disc->sectors());
    sound_at = after(from, now);
    play_state = 0x11;
    change(status | PLAYING | MOTOR, now);
    told = true;                                        // a play that takes the place of another is told too
}

void Cr511::contents(int64_t now) {
    const bool msf = command[1] & 2;
    const int track = command[2];
    if (!disc || track > last_track()) { error = 0x05; change(status | FAILED, now); return; }
    const int32_t at = track ? start_of(track) : disc->sectors();
    answer[0] = 0;
    answer[1] = kind_of(track ? track : last_track());
    answer[2] = (uint8_t)(track ? track : 1);
    answer[3] = (uint8_t)(track ? 0 : last_track());
    put(&answer[4], msf ? minutes(at + 150) : (uint32_t)at);
    answer_with(8, now);
}

void Cr511::place(int64_t now) {
    answer[0] = play_state == 0x11 && paused ? 0x12 : play_state;
    if (disc && (status & PLAYING) && still_at == NEVER) {
        const Disc::Track &track = disc->track_of(last_sector);
        const bool msf = command[1] & 2, pregap = last_sector < track.start;
        const int32_t inside = std::abs(last_sector - track.start);
        answer[1] = track.audio ? 0x10 : 0x14;
        answer[2] = (uint8_t)track.number;
        answer[3] = pregap ? 0 : 1;
        put(&answer[4], msf ? minutes(last_sector + 150) : (uint32_t)last_sector);
        put(&answer[8], msf ? minutes(inside) : (uint32_t)inside);
    }
    answer_with(13, now);
}

void Cr511::execute(int64_t now) {
    if (trace && command[0] != 0x81 && command[0] != 0x87) trace(trace_self, false, command.data(), received);
    received = 0;
    answer.fill(0);
    answer_length = 0;
    answering = false;
    answer_at = NEVER;
    const uint32_t first = big(&command[1]), last = big(&command[4]);
    if (command[0] == 0x01 || command[0] == 0x04 || command[0] == 0x06 || command[0] == 0x89) turning = true;      // these start the motor: the stop under way still ends, and leaves it on
    switch (command[0]) {
        case 0x00: case 0x80:                           // is anybody there
            answer[0] = 0xAA;
            answer[1] = 0x55;
            answer_with(2, now);
            break;
        case 0x01:                                      // seek
            last_sector = (int32_t)first;
            [[fallthrough]];
        case 0x04:                                      // motor on
            if (disc) change(status | MOTOR, now);
            break;
        case 0x02:                                      // read: the first sector, how many
            if (status & PLAYING) { stop_play(); status |= PLAYING; play_state = 0x15; }
            data_at = data_size = 0;
            sector = (int32_t)first;
            left = command[4] << 8 | command[5];
            sector_at = left && disc ? after(sector, now) : NEVER;
            change((uint8_t)((status & ~PLAYING) | MOTOR), now);
            break;
        case 0x05: play(0, 0, now); break;              // motor off
        case 0x06:                                      // the drive's own tests
            change(status | (command[1] == 0x80 && disc ? MOTOR | DONE : FAILED), now);
            break;
        case 0x09:                                      // play, by sectors
            play((int32_t)first, last == 0x7FFFFF && disc ? disc->sectors() : (int32_t)last, now);
            break;
        case 0x0A:                                      // play, by minutes
            play(first ? sector_of(first) : 0, last == 0xFFFFFF && disc ? disc->sectors() : last ? sector_of(last) : 0, now);
            break;
        case 0x0B: {                                    // play, by tracks (first, index, last, index: that one is left out)
            const int from = command[1], to = command[3];
            if (!from && !to) break;
            if (!disc || !from || from > last_track() || (to && to <= from)) { play(1, 0, now); break; }
            play(start_of(from), to ? start_of(to) : disc->sectors(), now);
            break;
        }
        case 0x81:                                      // the status
            status &= (uint8_t)~DONE;
            // a stop under way, read for the first time: its end is told a sector after this, never while the answer is still on its way (a driver may take the two for one)
            if (told && still_at != NEVER) still_at = std::max(still_at, now + second / 75);
            told = false;
            answer[0] = status;
            answer_with(1, now);
            break;
        case 0x82:                                      // the last error, which this clears
            answer[1] = error;
            answer[2] = status & FAILED;
            error = 0;
            status = (uint8_t)((status & ~FAILED) | READY | DONE);
            answer_with(6, now);
            break;
        case 0x83:
            std::memcpy(answer.data(), "MATSHITA0.96", 12);
            answer_with(12, now);
            break;
        case 0x84:                                      // the size of a sector (byte 1 of 0x80 and more: another setting, not known)
            if (!(command[1] & 0x80)) {
                const int size = command[2] << 8 | command[3];
                if (size == 2048 || size == 2336 || size == 2340 || size == Disc::RAW) sector_size = size;
            }
            status |= DONE;
            break;
        case 0x87: place(now); break;
        case 0x89:                                      // the first and the last track, and where the disc ends
            if (!disc) { error = 0x03; change(status | FAILED, now); break; }
            answer[0] = 1;
            answer[1] = (uint8_t)last_track();
            answer[2] = (uint8_t)(minutes(disc->sectors() + 150) >> 16);
            answer[3] = (uint8_t)(minutes(disc->sectors() + 150) >> 8);
            answer[4] = (uint8_t)minutes(disc->sectors() + 150);
            change(status | MOTOR, now);
            answer_with(5, now);
            break;
        case 0x8A: contents(now); break;
        case 0x8B: paused = (status & PLAYING) && !command[1]; break;
        case 0xA3: break;                               // the front panel drives it by itself: there is none here
        default: error = 0x05; change(status | FAILED, now); break;
    }
}

}
