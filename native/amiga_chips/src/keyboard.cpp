// The keyboard: see keyboard.h (MIT).
#include "keyboard.h"

#include <algorithm>
#include <bit>
#include <iterator>
#include <utility>

namespace rr_chips {
namespace {

// Without an answer for 143 milliseconds the keyboard believes that the computer lost a bit.
constexpr uint32_t PATIENCE = 500501;
// The shortest answer the keyboard must notice, one microsecond.
constexpr uint32_t ANSWER = 4;
constexpr uint8_t LAST_CODE_BAD = 0xf9, TOO_MANY = 0xfa, LAST_HELD = 0xfe, CAPS_LOCK = 0x62;

}  // namespace

void Keyboard::Keys::set(int key, bool on) {
    const uint64_t bit = uint64_t{1} << (key & 63);
    uint64_t &half = bits[key >> 6];
    half = on ? half | bit : half & ~bit;
}

int Keyboard::Keys::take_first() {
    const int half = bits[0] ? 0 : 1, at = std::countr_zero(bits[half]);
    bits[half] &= bits[half] - 1;
    return half * 64 + at;
}

void Keyboard::key(uint8_t raw, bool is_down) {
    const uint8_t key = raw & 0x7f;
    if (down.has(key) == is_down) return;
    down.set(key, is_down);
    bool up = !is_down;
    if (key == CAPS_LOCK) {
        if (up) return;
        light = !light;
        up = !light;
    }
    if (starts && !like_vamiga && (state == State::SelfTest || state == State::Lost)) return;     // the start reports what is held then
    if (count >= static_cast<int>(std::size(typed)) - like_vamiga)          // more than nine when it was switched on with ten waiting
        overflow = !like_vamiga;
    else
        typed[count++] = static_cast<uint8_t>(key | up << 7);
}

int Keyboard::work(bool line_held) {
    const bool answered = !line_held && held >= ANSWER;
    held = line_held ? held + 1 : 0;
    if (wait) wait--;
    switch (state) {
    case State::SelfTest:
        if (like_vamiga && answered) say(FIRST_HELD);
        else if (wait == 0) state = State::Lost, wait = BIT;
        break;
    case State::Lost:
        if (answered)
            say(is_bad ? LAST_CODE_BAD : FIRST_HELD);       // a code nobody answered comes again, after a word of warning
        else if (wait == 0)
            wait = PATIENCE + BIT;
        else if (wait == BIT - RISE)
            return 0;
        break;
    case State::Sending:
        if (answered) {
            // After the last bit it is the answer. Before, the computer has lost what it had of the code: it goes out again from its first bit.
            if (bits == 0 || like_vamiga)
                next();
            else
                say(code);
            break;
        }
        if (wait == BIT - RISE) {
            bits--;
            // Bits 6 to 0, then 7; a one pulls the line down.
            return !(std::rotl(code, 1) >> bits & 1);
        }
        if (wait == 0) {
            wait = BIT;
            if (bits == 0) state = State::Asking, wait = PATIENCE;
        }
        break;
    case State::Asking:
        if (answered) {
            next();
        } else if (wait == 0) {
            state = State::Lost;
            wait = BIT;
            if (like_vamiga)
                starts = true;
            else if (!starts && code != LAST_CODE_BAD)
                is_bad = true, bad = code;
        }
        break;
    case State::Idle:
        if (!line_held || like_vamiga) next();
        break;
    }
    return -1;
}

void Keyboard::say(uint8_t what) { state = State::Sending, wait = BIT, code = what, bits = 8; }

// The last code was answered, or there was none.
void Keyboard::next() {
    if (std::exchange(is_bad, false)) {
        say(bad);
    } else if (starts) {
        if (code == FIRST_HELD) starting = like_vamiga ? Keys{} : down;
        if (starting.any()) {
            say(static_cast<uint8_t>(starting.take_first()));
        } else {
            starts = false;
            say(LAST_HELD);
        }
    } else if (count > 0) {
        const uint8_t first = typed[0];
        std::copy(typed + 1, std::end(typed), typed);
        count--;
        say(first);
    } else if (std::exchange(overflow, false)) {
        say(TOO_MANY);
    } else {
        state = State::Idle;
    }
}

}  // namespace rr_chips
