"""pad_trace.py <folder> (started by pad_window.sh): in the scratch copy only, each pad event sent to the window is written down; and a queue of eight authored files."""
import json, os, sys
S = sys.argv[1]; sys.path.insert(0, S + '/src')
from retrorecomp import __version__ as APP, queue_state
p = S + '/src/retrorecomp/ui_bridge_front_end.py'; s = open(p).read()
a = "                    for event in pad.update(controller.poll(), time.monotonic(), enabled):\n"; assert a in s
t = "                        open('" + S + "/pad-events.txt','a').write((event if isinstance(event,str) else '%s:%s,%s'%event)+' ')\n"
if t not in s: open(p, 'w').write(s.replace(a, a + t))
os.makedirs(S + '/datas/settings', exist_ok=True); os.makedirs(S + '/roms', exist_ok=True); rows = []
for i in range(8):
    r = f'{S}/roms/Authored {i}.sms'; open(r, 'wb').write(b'\xf3\x18\xfe' + bytes([i]) * 32765)
    rows.append({'path': r, 'variant': '', 'system': '', 'video': None, 'cover': None})
json.dump({'schema': 2, 'app': APP, 'reading': queue_state.READING_REVISION, 'rows': rows}, open(S + '/datas/settings/queue.json', 'w'))
