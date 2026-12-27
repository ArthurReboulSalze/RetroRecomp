"""sweep.py <root> <label>: every C/C++ file under <root> that the host gcc accepts alone (-O1 -S, warnings kept), tried again with the
AArch64 gcc of the same version. Says which stop compiling, and the new warnings (unsigned char tests, casts). A file neither
accepts alone (it needs generated headers) is counted apart, never as a pass."""
import concurrent.futures as cf, os, subprocess, sys, json
from pathlib import Path
SKIP = ('/test', '/example', '/build', '/.git', '/doc', '/android', '/fuzz', '/msvc')

def sources(top):
    return [p for p in top.rglob('*') if p.suffix in ('.c', '.cpp', '.cc') and not any(s in str(p.relative_to(top.parent)).lower() for s in SKIP)]
def header_dirs(top):
    """Folders that hold headers, and their parents up to <top> (for `#include "pce/runtime.hpp"`), shallow first."""
    top = Path(top).resolve(); found = set()
    for p in top.rglob('*'):
        if p.suffix in ('.h', '.hpp', '.inc') and not any(s in str(p).lower() for s in SKIP):
            d = p.parent
            while d not in found:
                found.add(d)
                if d == top: break
                d = d.parent
    return [str(d) for d in sorted(found, key=lambda d: (len(d.parts), str(d)))]

def main():
    root = Path(sys.argv[1]).resolve(); label = sys.argv[2]; extra = sys.argv[3:]; files = sources(root)
    inc = [w for d in header_dirs(root) for w in ('-I', d)] + [w for x in extra for d in header_dirs(x) for w in ('-idirafter', d)]
    W = ['-Wtype-limits', '-Wcast-align', '-Wno-attributes', '-Wno-unused-result']
    def go(cc, p):
        cpp = p.suffix != '.c'
        a = [cc + ('g++' if cpp else 'gcc') + '-14', '-std=gnu++20' if cpp else '-std=gnu11', '-O1', '-fsyntax-only', *W, '-I', str(p.parent), *inc, str(p)]
        try: r = subprocess.run(['nice', '-n', '15', *a], capture_output=True, text=True, errors='replace', timeout=60)
        except subprocess.TimeoutExpired: return None, []
        return r.returncode, [l for l in r.stderr.splitlines() if 'error:' in l or 'warning:' in l]
    def one(p):
        rc, base = go('x86_64-linux-gnu-', p)
        if rc: return p, 'alone-no', []
        rc, arm = go('aarch64-linux-gnu-', p); new = [l for l in arm if l not in base]
        return p, 'ok' if rc == 0 else 'ARM-FAILS', new
    with cf.ThreadPoolExecutor(6) as ex: rows = list(ex.map(one, files))
    n = {k: sum(r[1] == k for r in rows) for k in ('ok', 'ARM-FAILS', 'alone-no')}
    print(label, len(files), 'files', n)
    for p, k, new in rows:
        for l in new[:3]: print(' ', k, l.replace(str(root) + '/', '')[:230])

if __name__ == '__main__': main()
