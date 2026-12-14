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
