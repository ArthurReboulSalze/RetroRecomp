// Runs the chips' own tests, which need no emulator, no ROM and no game (MIT).
#include "test.h"

static int failures = 0;

std::vector<Test> &tests() {
    static std::vector<Test> all;
    return all;
}

void failed(const char *file, int line, const char *what) {
    failures++;
    std::printf("%s:%d: %s\n", file, line, what);
}

int main() {
    int bad = 0;
    for (const Test &test : tests()) {
        const int before = failures;
        test.body();
        bad += failures != before;
        std::printf("%s %s\n", failures == before ? "ok    " : "FAILED", test.name);
    }
    std::printf("%zu tests, %d failed\n", tests().size(), bad);
    return bad != 0 || tests().empty();
}
