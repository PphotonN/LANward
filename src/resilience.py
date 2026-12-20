"""Reconnect and resume transfers within a job; never retry destructive metadata operations."""
import ftplib, socket, time, errno, os
from backend import Cancelled

NETWORK = (EOFError, ConnectionError, TimeoutError, socket.gaierror)
def transient(exc):
    if isinstance(exc,ftplib.error_temp):return str(exc).startswith(('421','425','426'))
    if isinstance(exc,OSError) and 'timed out object' in str(exc).lower():return True
    return isinstance(exc, NETWORK) or (isinstance(exc,OSError) and exc.errno in {errno.ECONNRESET,errno.ECONNABORTED,errno.EPIPE,errno.ETIMEDOUT,errno.ENETUNREACH,errno.EHOSTUNREACH}) or type(exc).__name__ in ('SSHException','NoValidConnectionsError','ChannelException')

def connection_lost(exc):
    if exc.__cause__ is not None and exc.__cause__ is not exc and connection_lost(exc.__cause__):return True
    # 450/451/452/550 are operation errors, not a dead control connection.
    if isinstance(exc,ftplib.error_temp):return str(exc).startswith(('421','425','426'))
    return transient(exc) or isinstance(exc,(ftplib.error_proto,ftplib.error_reply))

class Resilient:
    def __init__(self, factory, check, notice, retries=3):
        self.factory=factory; self.check=check; self.notice=notice; self.retries=retries; self.inner=None
    def close(self):
        if self.inner:
            self.inner.close(); self.inner=None
    def connect(self):
        self.close(); self.inner=self.factory()
        try:return self.inner.connect()
        except Exception:self.close();raise
    def ready(self):
        if self.inner is None:self.connect()
        return self.inner
    def wait(self,n):
        self.close(); self.notice(f'Connection lost · retry {n}/{self.retries}')
        for _ in range(min(n*5,15)):self.check();time.sleep(.2)
    def attempt(self,fn):
        for n in range(self.retries+1):
            self.check()
            try:return fn(self.ready())
            except Exception as e:
                if isinstance(e,Cancelled):self.close();raise
                if not connection_lost(e):raise
                if n==self.retries:self.close();raise
                self.wait(n+1)
    def file_size(self,path):return self.attempt(lambda a:a.file_size(path))
    def file_identity(self,path):return self.attempt(lambda a:a.file_identity(path))
    def ping(self):return self.attempt(lambda a:a.ping())
    def list(self,path):return self.attempt(lambda a:a.list(path))
    def ensure_dir(self,path):return self.attempt(lambda a:a.ensure_dir(path))
    def mutate(self,fn):
        # A lost acknowledgement is not proof that a write did not happen.
        self.check()
        try:return fn(self.ready())
        except Exception as e:
            if connection_lost(e) or isinstance(e,Cancelled):self.close()
            raise
    def mkdir(self,path):return self.mutate(lambda a:a.mkdir(path))
    def rename(self,a,b):return self.mutate(lambda c:c.rename(a,b))
    def delete(self,path,directory):return self.mutate(lambda a:a.delete(path,directory))
    def upload(self,local,remote,progress):
        initial=os.stat(local); total=initial.st_size; started=False; reported=0
        def job(a):
            nonlocal started,reported
            current=os.stat(local)
            if (current.st_size,current.st_mtime_ns)!=(initial.st_size,initial.st_mtime_ns):raise ValueError('Local source changed during transfer')
            offset=0
            if started and reported:
                try:offset=a.file_size(remote) or 0
                except ftplib.error_perm:offset=0
                if offset>total or offset>reported:offset=0
            started=True
            if hasattr(progress,'absolute'):progress.absolute(offset)
            def cb(n):
                nonlocal reported,offset
                self.check();offset+=n
                if hasattr(progress,'absolute'):progress.absolute(offset)
                elif offset>reported:progress(offset-reported)
                reported=max(reported,offset)
            try:a.upload(local,remote,cb,offset=offset)
            except (ftplib.error_perm,NotImplementedError):
                if not offset:raise
                self.notice('Server cannot resume upload · restarting file');offset=0
                if hasattr(progress,'absolute'):progress.absolute(0)
                a.upload(local,remote,cb,offset=0)
            actual=a.file_size(remote)
            if actual is not None and actual!=total:
                # Some old FTP servers accept REST but ignore it for STOR.
                self.notice('Upload size mismatch · restarting file');offset=0
                if hasattr(progress,'absolute'):progress.absolute(0)
                a.upload(local,remote,cb,offset=0)
                if a.file_size(remote)!=total:raise IOError('Uploaded size does not match source')
        return self.attempt(job)
    def download(self,remote,local,progress):
        reported=0; expected=[None]; identity=[None]; started=False
        def job(a):
            nonlocal reported,started
            size=a.file_size(remote); stamp=a.file_identity(remote)
            if started and (size!=expected[0] or (identity[0] and stamp!=identity[0])):raise ValueError('Remote source changed during transfer')
            expected[0]=size;identity[0]=stamp;offset=os.path.getsize(local) if started else 0;started=True
            if size is not None and offset>size:offset=0
            if hasattr(progress,'absolute'):progress.absolute(offset)
            def cb(n):
                nonlocal reported,offset
                self.check();offset+=n
                if hasattr(progress,'absolute'):progress.absolute(offset)
                elif offset>reported:progress(offset-reported)
                reported=max(reported,offset)
            try:a.download(remote,local,cb,offset=offset)
            except (ftplib.error_perm,NotImplementedError):
                if not offset:raise
                self.notice('Server cannot resume download · restarting file');offset=0
                if hasattr(progress,'absolute'):progress.absolute(0)
                a.download(remote,local,cb,offset=0)
            if size is not None and os.path.getsize(local)!=size:
                offset=0
                if hasattr(progress,'absolute'):progress.absolute(0)
                a.download(remote,local,cb,offset=0)
                if os.path.getsize(local)!=size:raise IOError('Downloaded size does not match source')
        return self.attempt(job)
