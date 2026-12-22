"""Our native code compiles for more than one processor (x86-64 today, ARM64 being prepared: the same sources for both).

An x86 header (`emmintrin.h` and its relatives) stops a build on any other processor: it is read behind a test of the processor
or of its vector unit, with plain C on the other side. The test follows the `#if` of every file under native/ and names the
includes that nothing guards. It compiles nothing: what an ARM64 build gives is checked by running one.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('.c', '.cc', '.cpp', '.h', '.hpp', '.inc')
X86_HEADER = re.compile(r'#\s*include\s*<((?:[a-z]*mmintrin|immintrin|x86intrin|x86gprintrin|intrin|cpuid)\.h)>')
# What a guard names: the processor, its vector unit, or a switch of ours that a line of the same file sets from them.
X86_TEST = re.compile(r'\b(?:__x86_64__|__i386__|__amd64__|__SSE\d?(?:_\d)?__|__AVX\d?__|_M_X64|_M_AMD64|_M_IX86)\b')
DIRECTIVE = re.compile(r'^\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)')
# Known and waiting: the Sega 32X's SH-2 cache lookup. It may leave this list, nothing joins it.
KNOWN = {('native/sh2_chain/sh2_runtime.h', 'emmintrin.h')}


def unguarded(text):
    """The x86 headers a source reads without a processor test around them. The `#else` of such a test guards nothing."""
    text = re.sub(r'/\*.*?\*/', ' ', text.replace('\\\r\n', ' ').replace('\\\n', ' '), flags=re.S)
    switches = set()            # RR_..._SIMD: defined to 1 inside a guarded part
    stack, found = [], []

    def tests_x86(condition):
        return bool(X86_TEST.search(condition)) or any(re.search(rf'\b{name}\b', condition) for name in switches)

    for line in text.splitlines():
        line = line.split('//')[0]
        directive = DIRECTIVE.match(line)
        if directive:
            word, condition = directive.groups()
            if word in ('if', 'ifdef'):
                stack.append(tests_x86(condition))
            elif word == 'ifndef':
                stack.append(False)
            elif word == 'elif' and stack:
                stack[-1] = tests_x86(condition)
            elif word == 'else' and stack:
                stack[-1] = False
            elif word == 'endif' and stack:
                stack.pop()
            continue
        defined = re.match(r'\s*#\s*define\s+(\w+)\s+1\s*$', line)
        if defined and any(stack):
            switches.add(defined[1])
        header = X86_HEADER.search(line)
        if header and not any(stack):
            found.append(header[1])
    return found


class NativePortability(unittest.TestCase):
    def test_x86_headers_are_guarded(self):
        found = {(path.relative_to(ROOT).as_posix(), header)
                 for path in sorted((ROOT / 'native').rglob('*')) if path.suffix in SOURCES
                 for header in unguarded(path.read_text(encoding='utf-8', errors='replace'))}
        self.assertEqual(found - KNOWN, set(), 'an x86 header needs `#if defined(__SSE2__) || defined(_M_X64)` and plain C beside it')
        self.assertEqual(KNOWN - found, set(), 'fixed: take it out of KNOWN')

    def test_the_reader_tells_a_guard_from_none(self):
        self.assertEqual(unguarded('#include <emmintrin.h>\n'), ['emmintrin.h'])
        self.assertEqual(unguarded('#if defined(__SSE2__)\n#include <emmintrin.h>\n#endif\n'), [])
        self.assertEqual(unguarded('#if defined(__SSE2__)\n#else\n#include <emmintrin.h>\n#endif\n'), ['emmintrin.h'])
        self.assertEqual(unguarded('#ifndef A_H\n#include <immintrin.h>\n#endif\n'), ['immintrin.h'])
        self.assertEqual(unguarded('#ifdef _M_X64\n#define FAST 1\n#endif\n#if FAST && \\\n  1\n#include <immintrin.h>\n#endif\n'), [])
        self.assertEqual(unguarded('/* #include <emmintrin.h> */\n// #include <emmintrin.h>\n'), [])


if __name__ == '__main__':
    unittest.main()
