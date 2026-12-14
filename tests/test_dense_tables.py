"""Dense lookup tables (retrorecomp/dense_tables.py and its C twin native/dense_table_emit.h): the narrowest type, the paged layout
only where it pays, the same text from both languages, and a generated table that reads back every value once compiled."""
import hashlib
import os
import random
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from retrorecomp import dense_tables as dt

ROOT = Path(__file__).resolve().parents[1]


def _compiler() -> str | None:
    if os.environ.get('CC') and shutil.which(os.environ['CC']):      # a worktree has no portable toolchain of its own
        return shutil.which(os.environ['CC'])
    try:                # the converter's own first: another clang of the PC (Visual Studio's headers) refuses the plain fopen
        from retrorecomp import toolchain
        candidate = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / ('clang.exe' if os.name == 'nt' else 'clang')
        if candidate.is_file():
            return str(candidate)
    except Exception:
        pass
    return next(filter(None, map(shutil.which, ('clang', 'gcc', 'cc'))), None)


def _cases() -> dict[str, list[int]]:
    rng = random.Random(1504)
    sparse = [0] * 300_000
    for start in range(0, 300_000, 40_000):                       # code islands in a sea of data
        for i in range(start, start + 3_000):
            sparse[i] = rng.randrange(1, 70_000)
    repeated = ([rng.randrange(1, 200) for _ in range(256)] * 60) + [0] * 9000
    return {
        'empty': [],
        'one': [7],
        'u8 edge': [0, 255] * 50,
        'u16 edge': [256, 0, 65535],
        'u32 edge': [65536, 1, 0],
        'dense': [rng.randrange(0, 40_000) for _ in range(5_000)],
        'sparse': sparse,
        'repeated': repeated,
        'short tail': [0] * 1_000 + [3] * 5 + [0] * 77,
    }


PINNED_TEXT = 'c19b705f8155899bef79922a4d766031ab971352afb57abe5bae5202b5611e74'


class RuleTests(unittest.TestCase):
    def test_the_narrowest_type(self):
        self.assertEqual(dt.narrowest(0), ('uint8_t', 1))
        self.assertEqual(dt.narrowest(255), ('uint8_t', 1))
        self.assertEqual(dt.narrowest(256), ('uint16_t', 2))
        self.assertEqual(dt.narrowest(65535), ('uint16_t', 2))
        self.assertEqual(dt.narrowest(65536), ('uint32_t', 4))
        with self.assertRaises(ValueError):
            dt.narrowest(1 << 32)
        with self.assertRaises(ValueError):
            dt.narrowest(-1)

    def test_flat_when_paging_does_not_pay_and_paged_when_it_does(self):
        cases = _cases()
        dense = dt.dense_map('m', cases['dense'])
        self.assertEqual((dense.layout, dense.ctype, dense.bytes), ('flat', 'uint16_t', 10_000))
        sparse = dt.dense_map('m', cases['sparse'])
        self.assertEqual((sparse.layout, sparse.ctype), ('paged', 'uint32_t'))
        self.assertLessEqual(sparse.bytes, sparse.flat_bytes * 0.75)
        repeated = dt.dense_map('m', cases['repeated'])
        self.assertEqual(repeated.layout, 'paged')
        self.assertLessEqual(repeated.distinct_pages, 3, 'one repeated page, the zero page, and at most one mixed page')

    def test_an_empty_map_is_still_valid_c_and_values_are_checked(self):
        self.assertIn('[1]={\n0\n}', dt.dense_map('m', []).text)
        with self.assertRaises(TypeError):
            dt.dense_map('m', [1, True])
        with self.assertRaises(TypeError):
            dt.dense_map('m', [1.5])

    def test_the_text_is_pinned(self):
        """The text of every case, fingerprinted: a change of the format changes executables and must be deliberate (update the
        fingerprint, and say it in docs/UPGRADES.md)."""
        text = ''.join(dt.dense_map('m', values).text for values in _cases().values())
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), PINNED_TEXT)

    def test_the_stated_size_is_what_is_written(self):
        sizes = {'uint8_t': 1, 'uint16_t': 2, 'uint32_t': 4}
        for name, values in _cases().items():
            with self.subTest(case=name):
                table = dt.dense_map('m', values)
                written = sum(sizes[ctype] * int(count) for ctype, count in re.findall(r'static const (uint\d+_t) \w+\[(\d+)\]', table.text))
                self.assertEqual(written, table.bytes)
                self.assertNotIn('*', table.text, 'no pointer: no relocation')

    def test_paged_only_at_three_quarters_or_less(self):
        for values in _cases().values():
            table = dt.dense_map('m', values)
            if table.layout == 'paged':
                self.assertLessEqual(4 * table.bytes, 3 * table.flat_bytes)


@unittest.skipUnless(_compiler(), 'no C compiler on this PC')
class CompiledTests(unittest.TestCase):
    """The generated tables compiled and read back, and the C twin's text equal to the Python module's."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.cc = _compiler()

    def _build(self, source: str, name: str) -> Path:
        c = self.folder / f'{name}.c'
        c.write_text(source, encoding='utf-8', newline='\n')
        exe = self.folder / (name + ('.exe' if os.name == 'nt' else ''))
        subprocess.run([self.cc, '-O1', '-std=c11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', f'-I{ROOT / "native"}',
                        str(c), '-o', str(exe)], check=True,
                       capture_output=True, timeout=300)
        return exe

    def test_every_value_reads_back_from_the_compiled_table(self):
        cases = _cases()
        text, checks = '#include <stdint.h>\n#include <stdio.h>\n', []
        for index, (name, values) in enumerate(cases.items()):
            table = dt.dense_map(f't{index}', values)
            text += table.text
            checks.append(f'for(uint32_t i=0;i<{len(values)}u;++i)sum{index}+=(uint64_t){table.reader}(i)*(i+1);'
                          f'printf("%llu\\n",(unsigned long long)sum{index});')
        text += 'int main(void){' + ''.join(f'uint64_t sum{i}=0;' for i in range(len(cases))) + ''.join(checks) + 'return 0;}\n'
        out = subprocess.run([str(self._build(text, 'read'))], capture_output=True, text=True, timeout=120, check=True).stdout.split()
        expected = [str(sum(v * (i + 1) for i, v in enumerate(values))) for values in cases.values()]
        self.assertEqual(out, expected)


    def test_the_c_twin_writes_the_same_text(self):
        """native/dense_table_emit.h, compiled, writes for each case the text retrorecomp/dense_tables.py writes."""
        driver = self._build('#include "dense_table_emit.h"\n'
                             'int main(int argc,char**argv){(void)argc;FILE*f=fopen(argv[1],"rb");size_t n=0,cap=1024;'
                             'uint32_t*v=(uint32_t*)malloc(cap*4);unsigned x;while(fscanf(f,"%u",&x)==1){'
                             'if(n==cap){cap*=2;v=(uint32_t*)realloc(v,cap*4);}v[n++]=x;}fclose(f);'
                             'FILE*o=fopen(argv[2],"wb");dense_emit(o,"m",v,n);fclose(o);return 0;}\n', 'twin')
        for name, values in _cases().items():
            with self.subTest(case=name):
                given, written = self.folder / 'values.txt', self.folder / 'out.c'
                given.write_text(' '.join(map(str, values)), encoding='ascii')
                subprocess.run([str(driver), str(given), str(written)], check=True, timeout=120)
                self.assertEqual(written.read_text(encoding='ascii'), dt.dense_map('m', values).text)

if __name__ == '__main__':
    unittest.main()
