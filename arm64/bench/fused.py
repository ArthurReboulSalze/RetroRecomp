"""fused.py <engine folder...>: AArch64 instructions that fuse a multiply and an add (gcc's default contraction), per engine, over the
files the cross gcc accepts alone at -O2; the same files with -ffp-contract=off. x86-64's baseline has no such instruction."""
import concurrent.futures as cf, os, re, subprocess, sys
from pathlib import Path
from sweep import header_dirs, sources
FP = re.compile(r'^\s*(fmadd|fmsub|fnmadd|fnmsub|fmla|fmls)\s', re.M)
for top in sys.argv[1:]:
    top = Path(top).resolve(); inc = [w for d in header_dirs(top) for w in ('-I', d)]
    files = sources(top)
    def go(p):
        out = []
        for more in ([], ['-ffp-contract=off']):
            cpp = p.suffix != '.c'
            r = subprocess.run(['nice', '-n', '15', 'aarch64-linux-gnu-' + ('g++' if cpp else 'gcc') + '-14', '-std=gnu++20' if cpp else '-std=gnu11', '-O2', '-w', '-S', '-o', '-', *more,
                                '-I', str(p.parent), *inc, '-idirafter', str(Path(os.environ['RR_ARM64_WORK']) / 'x64/.deps/SDL/include'), str(p)], capture_output=True, text=True, errors='replace')
            if r.returncode: return None
            out.append(len(FP.findall(r.stdout)))
        return p, *out
    with cf.ThreadPoolExecutor(5) as ex: rows = [r for r in ex.map(go, files) if r]
    print(top.name, f'{len(rows)} of {len(files)} files compiled; fused: default {sum(r[1] for r in rows)}, contract off {sum(r[2] for r in rows)}', flush=True)
    for r in sorted(rows, key=lambda r: -r[1])[:4]:
        if r[1]: print("   ", r[1], r[0].relative_to(top), flush=True)
