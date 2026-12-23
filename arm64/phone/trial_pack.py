"""trial_pack.py <trial.tar> <name...> (Linux, RR_ARM64_WORK set): the bench's runs of these programs, with the digests x86-64 gave, packed for the
phone (trial.sh). The archive holds input scripts and digests only, no game."""
import json, os, shutil, sys, tarfile, tempfile
from pathlib import Path
B = Path(os.environ['RR_ARM64_WORK']); O = Path(tempfile.mkdtemp())
def rep(n): return json.loads(next((B/'work-x64/out'/n).rglob('conversion-report.json')).read_text())
W = lambda n: json.loads((B/f'work-x64/witness/{n}.json').read_text()); runs = []
def folder(n): return next(p.name for p in (B/'work-x64/out'/n).iterdir() if p.is_dir() and p.name != 'datas')      # the machine's own folder
def script(n, route, source):
    if not source or not Path(source).is_file(): return None
    t = f'{n}-{route}.txt'; shutil.copy2(source, O/t); return t
def add(n, route, frames, args, want, kind): runs.append(dict(game=n, folder=folder(n), route=route, frames=frames, args=[str(a) for a in args], want=want, kind=kind))
def sega(n, w):
    p = [x for v in w['press'] for x in ('--press', v)]; f = w['frames']
    base = ['--headless','--frames',f,'--log','@log','--vdp-trace','@rows','--dump-frame',f,'--dump-out','@last',*p]
    add(n,'play',f,[*base,'--audio-wav','@sound'],{'rows':w['delivered']['vdp_trace'],'last':w['delivered']['last_picture'],'sound':w['delivered']['sound_wav']},'native')
    add(n,'play',f,[*base,'--interp'],{'rows':w['reference']['vdp_trace'],'last':w['reference']['last_picture']},'interpreter')
def z80(n, w):
    work = Path(rep(n)['build_directory'])
    for r, d in w['routes'].items():
        s = script(n, r, work/'routes'/f'{r}.inputs'); a = ['--headless','--frames',d['frames'],*(['--script','@/'+s] if s else [])]
        add(n,r,d['frames'],[*a,'--rows','@rows','--audio','@sound','--picture' if w['system']=='cpc' else '--frame','@last','--report','@report'],{'rows':d['rows'],'sound':d['sound'],'last':d['last_picture']},'native')
def frames(n, w):
    data = rep(n); project = Path(data['build_directory']); system = w['system']
    for c in data['final_checks']:
        r = c.get('scenario') or c.get('name') or c.get('route'); d = w['routes'][r]; f = d['frames']
        if system in ('gb','gbc'):
            s = c.get('input_script'); i = ['--input',s] if s else []        # the text itself, not a file
            add(n,r,f,['--headless','--limit-frames',f,'--report-interpreter-hotspots','--frame-trace','@rows','--dump-state','@end',*i],{'rows':d['rows'],'end':d['end_state']},'native')
            side = B/f'work-x64/witness/{n}-lockstep.json'                      # witness_frames.py lockstep: 60 frames of this route
            if r == 'play_r' and side.is_file(): add(n,r,60,['--differential','--differential-frames',60,*i],{'printed':json.loads(side.read_text())['printed'][-1]},'lockstep')
        elif system == 'nes':
            s = None if r=='boot' else script(n,r,project/(r.replace('_','-')+'.input')); i = ['--input','@/'+s] if s else []
            b = ['--frames',f,*i,'--hash-out','@rows','--wav-out','@sound']
            add(n,r,f,b,{'rows':d['rows'],'pcm':d['sound'][0]},'native'); add(n,r,f,[*b,'--interp-only'],{'rows':d['rows'],'pcm':d['sound'][0]},'interpreter')
        else:
            s = script(n,r,project.parent/'checks/inputs'/f'{r}.inputs'); b = ['--headless','--frames',f,'--script','@/'+s,'--trace','@rows','--report','@report','--pcm','@sound']
            add(n,r,f,b,{'rows':d['rows'],'sound':d['sound'][0]},'native'); add(n,r,f,[*b,'--reference'],{'rows':d['rows'],'sound':d['sound'][0]},'interpreter')
for n in sys.argv[2:]:
    w = W(n); (sega if 'routes' not in w else frames if w['system'] in ('gb','gbc','nes','pce') else z80)(n, w)
(O/'runs.json').write_text(json.dumps(runs, indent=1)); shutil.copy2(Path(__file__).parent/'trial.py', O)
with tarfile.open(sys.argv[1],'w') as t: t.add(O, 'trial')
print(len(runs), 'runs', sorted(p.name for p in O.iterdir())); shutil.rmtree(O)
