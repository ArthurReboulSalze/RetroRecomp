// The smallest test frame: TEST(name) { CHECK(...); SAME(found, wanted); }, and main.cpp runs them all (MIT).
#pragma once
#include <cstdint>
#include <cstdio>
#include <utility>
#include <vector>

struct Test {
    const char *name;
    void (*body)();
};
std::vector<Test> &tests();
// Counts a check that failed, and says where.
void failed(const char *file, int line, const char *what);

struct Registered {
    Registered(const char *name, void (*body)()) { tests().push_back({name, body}); }
};
#define TEST(name) \
    static void name(); \
    static const Registered registered_##name(#name, name); \
    static void name()
#define CHECK(...) ((__VA_ARGS__) ? void() : failed(__FILE__, __LINE__, #__VA_ARGS__))
// Numbers: what was found, what was wanted.
#define SAME(found, ...) same(__FILE__, __LINE__, #found, found, __VA_ARGS__)
template <class A, class B> void same(const char *file, int line, const char *what, const A &found, const B &wanted) {
    if (static_cast<long long>(found) == static_cast<long long>(wanted)) return;
    failed(file, line, what);
    std::printf("  found %lld ($%llx), wanted %lld ($%llx)\n", static_cast<long long>(found), static_cast<unsigned long long>(found),
                static_cast<long long>(wanted), static_cast<unsigned long long>(wanted));
}

using Words = std::vector<uint16_t>;
using Bytes = std::vector<uint8_t>;

inline void put(Bytes &ram, uint32_t at, const Words &words) {
    for (const uint16_t word : words) ram[at++] = static_cast<uint8_t>(word >> 8), ram[at++] = static_cast<uint8_t>(word);
}
inline uint16_t word(const Bytes &ram, uint32_t at) { return static_cast<uint16_t>(ram[at] << 8 | ram[at + 1]); }

struct Write {
    uint16_t reg, value;
};
