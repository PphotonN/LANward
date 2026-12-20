"""Queue planning and logical-byte progress (no UI dependencies)."""
from dataclasses import dataclass
from collections import deque
from pathlib import Path
from backend import Entry, remote_join, safe_local_child
from resilience import connection_lost
import time

@dataclass
class Work:
    entry: Entry
    remote: str
    local: Path


def plan_job(adapter, job, check, errors=None):
    """Enumerate once. Report individual unreadable entries without losing siblings."""
    result=[]
    def visit(e,r,l,depth=0):
        check()
        if depth>128: raise ValueError('Directory nesting exceeds 128 levels')
        if e.link or l.is_symlink(): raise ValueError(f'Symbolic link skipped: {e.name}')
        if not job['download']:
            st=l.stat(); e=Entry(e.name,l.is_dir(),st.st_size)
        elif not e.directory and e.size is None:
            e=Entry(e.name,False,adapter.file_size(r),e.modified)
        result.append(Work(e,r,l))
        if e.directory:
            children=adapter.list(r)[1] if job['download'] else [Entry(p.name,p.is_dir(),link=p.is_symlink()) for p in sorted(l.iterdir())]
            for c in children:safe_visit(c,r,l,depth+1)
    def safe_visit(e,r,l,depth=0):
        from backend import Cancelled
        try:visit(e,remote_join(r,e.name),safe_local_child(l,e.name),depth)
        except Cancelled:raise
        except Exception as exc:
            if errors is None or connection_lost(exc):raise
            errors.append(f'{r}/{e.name}: {exc}')
    for e in job['items']:safe_visit(e,job['remote'],job['local'])
    return result

class Batch:
    def __init__(self,clock=time.monotonic):
        self.clock=clock;self.jobs={};self.active=None;self.samples=deque();self.last=None;self.speed=0.;self.file=None;self.file_speed=0.;self.file_samples=deque()
    def add(self,jid):
        self.jobs[jid]=dict(total=None, sizes=None, total_bytes=0, unknown_sizes=0, complete=0, failed_files=0, scan_issues=0, bytes=0, current=0, confirmed_sizes=[], state='waiting')
    def plan(self,jid,work):
        if jid in self.jobs:
            j=self.jobs[jid];j['sizes']=[w.entry.size for w in work if not w.entry.directory];j['total']=len(j['sizes']);j['total_bytes']=sum(n or 0 for n in j['sizes']);j['unknown_sizes']=sum(n is None for n in j['sizes'])
    def set_size(self,j,i,n):
        if j['sizes'] is None or not 0<=i<len(j['sizes']):return
        old=j['sizes'][i];j['sizes'][i]=n;j['total_bytes']+=(n or 0)-(old or 0);j['unknown_sizes']+=int(n is None)-int(old is None)
    def scan_issues(self,jid,count):
        if jid in self.jobs:self.jobs[jid]['scan_issues']=count
    def start(self,jid):
        self.active=jid;self.jobs[jid]['state']='active';self.file=None;self.last=None;self.samples.clear();self.speed=0.
        self.sample()
    def begin(self,name,total):
        self.file=(name,total,0);self.file_speed=0.;self.file_samples=deque([(self.clock(),0)])
        if self.active:
            j=self.jobs[self.active];j['current']=0
            self.set_size(j,j['complete']+j['failed_files'],total)
    def progress(self,n):
        if self.file and self.active:
            name,total,_=self.file;n=max(0,n);n=min(n,total) if total is not None else n
            self.file=(name,total,n);self.sample_file(n);self.jobs[self.active]['current']=n;self.sample()
    def sample_file(self,n):
        now=self.clock();q=self.file_samples
        if q and n<q[-1][1]:q.clear();self.file_speed=0.
        if not q or now-q[-1][0]>=.25:q.append((now,n))
        while len(q)>1 and q[1][0]<=now-5:q.popleft()
        if q and now-q[0][0]>=.5:self.file_speed=max(0,(n-q[0][1])/(now-q[0][0]))
    def complete(self,n):
        j=self.jobs[self.active];i=j['complete']+j['failed_files'];j['complete']+=1;j['bytes']+=n;j['confirmed_sizes'].append(n);j['current']=0
        self.set_size(j,i,n)
        if self.file:self.file=(self.file[0],n,n)
        self.sample()
    def fail_file(self,name,total):
        if self.active:
            j=self.jobs[self.active];j['failed_files']+=1;j['current']=0;self.file=None;self.sample()
    def finish(self,success):
        if self.active:
            j=self.jobs[self.active];j['state']='done' if success else 'failed';j['current']=0
            self.active=None;self.last=None;self.samples.clear();self.speed=0.
    def remove(self,jid):self.jobs.pop(jid,None)
    def retry(self,jid):
        # Keep completed bytes/files in the same batch while re-planning only the rest.
        old=self.jobs[jid];key=jid+'#completed'
        if old['complete']:
            if key not in self.jobs:self.add(key)
            h=self.jobs[key];h['confirmed_sizes'].extend(old['confirmed_sizes']);h['sizes']=list(h['confirmed_sizes']);h['complete']=h['total']=len(h['sizes']);h['bytes']=sum(h['sizes']);h['total_bytes']=h['bytes'];h['unknown_sizes']=0;h['state']='done'
        self.add(jid)
    def logical(self):return sum(j['bytes']+j['current'] for j in self.jobs.values())
    def sample(self):
        now=self.clock();n=self.logical()
        if self.last is not None and n<self.last[1]:self.samples.clear();self.last=None;self.speed=0.
        if self.last is None or now-self.last[0]>=.25:
            self.last=(now,n);self.samples.append(self.last)
        while len(self.samples)>1 and self.samples[1][0]<=now-15:self.samples.popleft()
        if self.active and self.samples and now-self.samples[0][0]>=.5:
            t,b=self.samples[0];self.speed=max(0,(n-b)/(now-t))
    def snapshot(self):
        if self.active:
            self.sample()
            if self.file:self.sample_file(self.file[2])
        jobs=list(self.jobs.values());counting=sum(j['total'] is None for j in jobs);known=sum(j['total'] or 0 for j in jobs);completed=sum(j['complete'] for j in jobs);scan_issues=sum(j['scan_issues'] for j in jobs);unknown=counting or scan_issues or any(j['unknown_sizes'] for j in jobs)
        total=None if unknown else sum(j['total_bytes'] for j in jobs);done=self.logical();failed=sum(j['state']=='failed' for j in jobs);remaining=None if counting or scan_issues else max(0,known-completed)
        pct=None if total is None else min(100,100*done/total) if total else (100 if jobs and all(j['state']=='done' for j in jobs) else 0)
        eta=(max(0,total-done)/self.speed) if self.active and not failed and not any(j['failed_files'] for j in jobs) and total is not None and self.speed>0 and remaining else None
        return dict(total_files=None if counting or scan_issues else known,known_files=known,completed=completed,remaining=remaining,total=total,done=done,percent=pct,speed=self.speed,eta=eta,counting=counting,scan_issues=scan_issues,failed=failed,failed_files=sum(j['failed_files'] for j in jobs))
