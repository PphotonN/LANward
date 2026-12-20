import sys,os,tempfile,time,tkinter as tk
from pathlib import Path
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parent.parent/'src'));import localftp as ui
from backend import Entry
from transfer_stats import Work
with tempfile.TemporaryDirectory() as d:
 ui.STATE=Path(d)/'workspace.json';root=tk.Tk();app=ui.App(root);root.update();s=app.add(dict(ui.default_profile('bench'),local=d),'');root.update();p=s.remote
 entries=[Entry(f'file_{i:05d}.bin',False,i) for i in range(10000)]
 def measure(label,fn):
  t=time.perf_counter();fn();root.update_idletasks();print(label,round((time.perf_counter()-t)*1000,2),'ms',flush=True)
 measure('listing 10k',lambda:p.show('/',entries));measure('unchanged refresh 10k',lambda:p.show('/',entries,False));measure('sort 10k',lambda:p.sort('size'))
 for i in range(5):app.add(dict(ui.default_profile(f'bench{i}'),local=d),'')
 root.update()
 measure('500 idle polls / 6 tabs',lambda:[app.poll_events() for _ in range(500)])
 s.batch.add('bench');s.batch.plan('bench',[Work(e,'/',Path(d)) for e in entries]);s.batch.start('bench');s.batch.begin('a',10000000)
 measure('500 progress snapshots / 10k files',lambda:[s.render_stats() for _ in range(500)])
 root.after_cancel(app.poll_id);root.destroy()
