"""share_msx.py <tree> <share|build|reference> <name...>: the MSX and MSX2 programs of share.sh; the witness itself is witness_z80.py.
  share     (arm): the x86-64 project (same generated C) without its programs, and its report
  build     (arm): the game, compiled as the converter does; delivered beside the report
  reference (arm): the interpreter-only program compiled here plays the routes again and its rows replace the shared ones, which witness_z80.py then
                   compares with the native ones"""
import sys; from pathlib import Path
tree, what, names = sys.argv[1], sys.argv[2], sys.argv[3:]; sys.argv = [sys.argv[0], tree]
sys.path.insert(0, str(Path(__file__).parent))
import witness_frames as g
import json, shutil, subprocess, time
from retrorecomp import msx_build
for name in names:
    path, data = g.report_of(name); source = g.project_of(data); work = Path(str(source).replace(str(g.B / 'x64'), str(g.ROOT))); o = g.W / 'out' / name
    if what == 'share':
        shutil.rmtree(work, ignore_errors=True); shutil.copytree(source, work, ignore=shutil.ignore_patterns('build', 'packed-*', '*.log', 'probe', 'start-trial', 'states'))
        for p in work.rglob('*'):
            if p.is_file() and p.suffix in g.TEXT and str(g.B / 'x64').encode() in (b := p.read_bytes()): p.write_bytes(b.replace(str(g.B / 'x64').encode(), str(g.ROOT).encode()))
        shutil.copytree(source / 'states', work / 'states', dirs_exist_ok=True)
        shutil.rmtree(o, ignore_errors=True); o.mkdir(parents=True); (o / 'conversion-report.json').write_text(path.read_text(encoding='utf-8').replace(str(g.B / 'x64') + '/', str(g.ROOT) + '/'), encoding='utf-8'); (o / 'shared-project').write_text('yes\n')
    elif what == 'build':
        start = time.time(); made = msx_build.build(work, ('game', 'msx_reference')); shutil.copy2(made['game'], o / data['executable'])
        print('built', name, made['game'].stat().st_size, f'{time.time() - start:.0f} s')
    else:
        from retrorecomp import msx_rom
        from retrorecomp.msx_conversion import WATCH
        from retrorecomp.platforms import build_executable
        checks = data['msx_checks']; exe = build_executable(work / 'build', 'msx_reference')
        cart = msx_rom.read_cartridge(next(p for p in (g.B / 'roms').glob(name + '.*')))
        args = ['--main', work / 'bios_main.rom']
        for flag, file in (('--logo', 'bios_logo.rom'), ('--sub', 'bios_sub.rom')):
            if (work / file).is_file(): args += [flag, work / file]
        args += ['--mapper-kib', checks['mapper_ram_kib']]
        if (work / 'bios_fm.rom').is_file(): args += ['--fmbios', work / 'bios_fm.rom']
        kind = checks['mapper']; args += ['--mapper', kind]
        if kind == 'plain': args += ['--cart-base', checks['cartridge_base'], *(['--mirrored'] if checks['mirrored'] else [])]
        if checks['standard'] == 'pal': args += ['--pal']
        for route in data['final_checks']:
            n = route['name']; rows = work / 'routes' / f'{n}-reference.csv'; kept = rows.read_bytes(); rows.unlink()
            watch = [w for a in WATCH for w in ('--watch', f'{a:04X}')]
            done = subprocess.run([str(a) for a in (exe, *args, '--frames', route['frames'], *watch, '--script', work / 'routes' / f'{n}.inputs', '--rows', rows, '--cart', '-')],
                                  input=msx_build.padded(cart.data, kind), capture_output=True)
            here = rows.read_bytes() if rows.is_file() else b''
            print(name, n, 'reference interpreter on', tree, 'exit', done.returncode, 'same rows as the x86-64 conversion:', here == kept, len(here.splitlines()) - 1, done.stderr[-300:].decode())
            if not here: rows.write_bytes(kept)
