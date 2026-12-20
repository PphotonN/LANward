"""Protocol adapters and file transfer helpers. No UI dependencies."""
from __future__ import annotations
import ftplib, os, posixpath, re, ssl, stat, socket, logging
logger=logging.getLogger("LANward")
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Entry:
    name: str
    directory: bool
    size: int | None = None
    modified: str = ''
    link: bool = False

class Cancelled(Exception): pass

def mlsd_time(value):
    # MLSD 'modify' is YYYYMMDDHHMMSS[.sss] in UTC; show it like the other listings.
    if len(value)>=12 and value[:12].isdigit():
        import datetime, calendar
        try:
            t=datetime.datetime(int(value[:4]),int(value[4:6]),int(value[6:8]),int(value[8:10]),int(value[10:12]))
            return datetime.datetime.fromtimestamp(calendar.timegm(t.timetuple())).strftime('%Y-%m-%d %H:%M')
        except (ValueError,OverflowError,OSError):pass
    return value

def remote_join(base, name):
    if not name or name in ('.', '..') or '/' in name or '\\' in name or '\r' in name or '\n' in name or '\x00' in name:
        raise ValueError(f'Invalid file name: {name!r}')
    return posixpath.join(base, name)

def remote_parent(path):
    return posixpath.dirname(path.rstrip('/')) or '/'

def parse_list(lines):
    entries=[]; unknown=[]
    for line in lines:
        if not line.strip() or re.fullmatch(r'total\s+\d+', line.strip(), re.I): continue
        m=re.match(r'^([dl-][rwxstST-]{9}[+@.]?)\s+\d+\s+\S+\s+\S+\s+(\d+)\s+(\S+\s+\d+\s+\S+)\s+(.*)$',line)
        if m:
            mode,size,date,name=m.groups(); link=mode[0]=='l'
            if link: name=name.split(' -> ',1)[0]
            if name not in ('.','..'): entries.append(Entry(name,mode[0]=='d',int(size),date,link))
            continue
        m=re.match(r'^(\d{2}[-/]\d{2}[-/]\d{2,4})\s+(\d{1,2}:\d{2}(?:\s*[AP]M)?)\s+(<DIR>|[\d,]+)\s+(.+)$',line,re.I)
        if m:
            date,time,size,name=m.groups(); isdir=size.upper()=='<DIR>'
            if name not in ('.','..'): entries.append(Entry(name,isdir,None if isdir else int(size.replace(',','')),date+' '+time))
            continue
        unknown.append(line)
    if unknown: raise ValueError('Unsupported FTP directory listing: '+unknown[0][:180])
    return entries

class FTP:
    def __init__(self,p,password):
        self.p=p; self.password=password; self.c=None; self.mlsd_supported=None; self.mdtm_supported=None
    def connect(self):
        p=self.p
        if p['protocol']=='FTPS':
            c=ftplib.FTP_TLS(context=ssl.create_default_context(),timeout=p['timeout'],encoding=p['encoding'])
        else: c=ftplib.FTP(timeout=p['timeout'],encoding=p['encoding'])
        self.c=c
        try:
            c.connect(p['host'],p['port']);
            try:c.sock.setsockopt(socket.SOL_SOCKET,socket.SO_KEEPALIVE,1)
            except OSError:pass
            c.login(p['username'] or 'anonymous',self.password or '')
            if isinstance(c,ftplib.FTP_TLS): c.prot_p()
            c.set_pasv(p['passive']); c.voidcmd('TYPE I');start=c.pwd();logger.info('FTP control connected: %s:%s',p['host'],p['port']);return start
        except Exception: self.close(); raise
    def close(self):
        if self.c:
            logger.info('FTP control closed: %s:%s',self.p['host'],self.p['port'])
            try: self.c.close()
            except Exception: pass
            self.c=None
    def ping(self):
        try:self.c.voidcmd('NOOP')
        except ftplib.error_perm as e:
            if str(e)[:3] not in ('500','501','502','504','550'):raise
            self.c.pwd()
    def list(self,path):
        # CWD then listing works on legacy console servers which reject LIST /path.
        c=self.c; c.cwd(path); path=c.pwd()
        try:
            if self.mlsd_supported is False:raise ValueError('MLSD unavailable')
            out=[]
            for name,facts in c.mlsd():
                typ=facts.get('type','').lower()
                if typ in ('cdir','pdir') or name in ('.','..'): continue
                if typ not in ('dir','file') and 'slink' not in typ and 'symlink' not in typ:
                    raise ValueError('Unsupported MLSD entry type: '+typ)
                out.append(Entry(name,typ=='dir',int(facts['size']) if facts.get('size','').isdigit() else None,mlsd_time(facts.get('modify','')),typ not in ('dir','file')))
            self.mlsd_supported=True;return path,out
        except (ftplib.error_perm,ftplib.error_reply,ValueError) as exc:
            if isinstance(exc,ftplib.error_perm) and str(exc)[:3] in ('500','501','502','504'):self.mlsd_supported=False
            lines=[]; c.retrlines('LIST',lines.append); return path,parse_list(lines)
    def mkdir(self,path): self.c.mkd(path)
    def ensure_dir(self,path):
        try: self.mkdir(path)
        except ftplib.error_perm:
            old=self.c.pwd(); self.c.cwd(path); self.c.cwd(old)
    def rename(self,a,b): self.c.rename(a,b)
    def delete(self,path,directory):
        if directory: self.c.rmd(path)
        else: self.c.delete(path)
    def file_size(self,path):
        self.c.voidcmd('TYPE I')
        try:return self.c.size(path)
        except ftplib.error_perm:
            _,items=self.list(remote_parent(path))
            return next((e.size for e in items if e.name==posixpath.basename(path) and not e.directory),None)
    def file_identity(self,path):
        if self.mdtm_supported is False:return None
        try:return self.c.sendcmd('MDTM '+path)
        except ftplib.error_perm as exc:
            if str(exc)[:3] in ('500','501','502','504'):self.mdtm_supported=False
            return None
    def upload(self,local,remote,progress,offset=0):
        with open(local,'rb') as f:
            f.seek(offset); self.c.storbinary('STOR '+remote,f,blocksize=128*1024,callback=lambda b:progress(len(b)),rest=offset or None)
    def download(self,remote,local,progress,offset=0):
        with open(local,'ab' if offset else 'wb') as f:
            def write(b): f.write(b); progress(len(b))
            self.c.retrbinary('RETR '+remote,write,blocksize=128*1024,rest=offset or None)

class SFTP:
    def __init__(self,p,password,trust): self.p=p; self.password=password; self.trust=trust; self.ssh=None; self.c=None
    def connect(self):
        try: import paramiko
        except ImportError: raise RuntimeError('SFTP requires Paramiko. Run install_optional.bat / install_optional.sh.')
        import base64,hashlib
        from pathlib import Path
        p=self.p; trust=self.trust
        known=Path.home()/'.ssh'/'known_hosts'; appknown=Path(p['_known_hosts']); appknown.parent.mkdir(parents=True,exist_ok=True)
        class Verify(paramiko.MissingHostKeyPolicy):
            def missing_host_key(self,client,hostname,key):
                fp=base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
                if not trust(hostname,key.get_name(),'SHA256:'+fp): raise RuntimeError('SSH host key not trusted')
                client.get_host_keys().add(hostname,key.get_name(),key); client.save_host_keys(str(appknown))
        ssh=paramiko.SSHClient(); self.ssh=ssh
        ssh.load_system_host_keys()
        if known.exists(): ssh.load_system_host_keys(str(known))
        if appknown.exists(): ssh.load_host_keys(str(appknown))
        ssh.set_missing_host_key_policy(Verify())
        try:
            ssh.connect(p['host'],port=p['port'],username=p['username'],password=self.password or None,timeout=p['timeout'],auth_timeout=p['timeout'],banner_timeout=p['timeout'],look_for_keys=True,allow_agent=True)
            self.c=ssh.open_sftp(); self.c.get_channel().settimeout(p['timeout']); return self.c.normalize('.')
        except Exception: self.close(); raise
    def close(self):
        if self.c:
            try: self.c.close()
            except Exception: pass
        if self.ssh:
            try: self.ssh.close()
            except Exception: pass
        self.c=None; self.ssh=None
    def ping(self):self.c.stat('.')
    def list(self,path):
        import datetime
        path=self.c.normalize(path); out=[]
        for a in self.c.listdir_attr(path):
            out.append(Entry(a.filename,stat.S_ISDIR(a.st_mode),a.st_size,datetime.datetime.fromtimestamp(a.st_mtime).strftime('%Y-%m-%d %H:%M') if a.st_mtime else '',stat.S_ISLNK(a.st_mode)))
        return path,out
    def mkdir(self,path): self.c.mkdir(path)
    def ensure_dir(self,path):
        try: self.mkdir(path)
        except OSError:
            if not stat.S_ISDIR(self.c.stat(path).st_mode): raise
    def rename(self,a,b): self.c.rename(a,b)
    def delete(self,path,directory): self.c.rmdir(path) if directory else self.c.remove(path)
    def file_size(self,path):
        try:return self.c.stat(path).st_size
        except FileNotFoundError:return None
    def file_identity(self,path):return self.c.stat(path).st_mtime
    def upload(self,local,remote,progress,offset=0):
        with open(local,'rb') as f, self.c.open(remote,'r+b' if offset else 'wb') as g:
            f.seek(offset);g.seek(offset)
            while b:=f.read(128*1024): g.write(b); progress(len(b))
    def download(self,remote,local,progress,offset=0):
        with self.c.open(remote,'rb') as f, open(local,'ab' if offset else 'wb') as g:
            f.seek(offset)
            while b:=f.read(128*1024): g.write(b); progress(len(b))

def local_time(ts):
    import datetime
    try:return datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')
    except (ValueError,OverflowError,OSError):return ''

def local_entries(path):
    out=[]
    with os.scandir(path) as it:
        for e in it:
            try:
                s=e.stat(follow_symlinks=False); link=e.is_symlink()
                out.append(Entry(e.name,e.is_dir(follow_symlinks=False),s.st_size,local_time(s.st_mtime),link))
            except OSError: continue
    return out

def upload_tree(adapter,local,remote,check,report,overwrite,listing=None):
    """listing: optional {remote folder: set of names} cache shared by one job, so
    a folder with many files is listed once instead of once per file."""
    check(); local=Path(local)
    if local.is_symlink(): raise ValueError(f'Symbolic link skipped: {local}')
    if listing is None: listing={}
    if local.is_dir():
        adapter.ensure_dir(remote)
        for child in sorted(local.iterdir()): upload_tree(adapter,child,remote_join(remote,child.name),check,report,overwrite,listing)
    else:
        parent=remote_parent(remote); name=posixpath.basename(remote)
        if not overwrite:
            if parent not in listing: listing[parent]={e.name for e in adapter.list(parent)[1]}
            if name in listing[parent]: raise FileExistsError(remote)
        total=local.stat().st_size; progress=report(local.name,total)
        adapter.upload(local,remote,progress); check()
        if parent in listing: listing[parent].add(name)

def download_tree(adapter,entry,remote,local,check,report,overwrite):
    check(); local=Path(local)
    if entry.link or local.is_symlink(): raise ValueError(f'Symbolic link skipped: {entry.name}')
    if entry.directory:
        local.mkdir(exist_ok=True)
        _,items=adapter.list(remote)
        for child in items:
            dest=safe_local_child(local,child.name)
            download_tree(adapter,child,remote_join(remote,child.name),dest,check,report,overwrite)
    else:
        if local.exists() and not overwrite: raise FileExistsError(str(local))
        import tempfile
        fd,tmp=tempfile.mkstemp(prefix='.localftp-',suffix='.part',dir=local.parent); os.close(fd)
        try:
            progress=report(entry.name,entry.size); adapter.download(remote,tmp,progress); check()
            if entry.size is not None and os.path.getsize(tmp)!=entry.size: raise IOError('Downloaded size does not match server listing')
            if overwrite: os.replace(tmp,local)
            else:
                # Exclusive publication, never overwrite an existing file.
                try:
                    os.link(tmp,local); os.unlink(tmp)
                except FileExistsError: raise
                except OSError:
                    # FAT32 and some network filesystems cannot create hard links.
                    import shutil
                    dest=open(local,'xb')
                    try:
                        with dest, open(tmp,'rb') as source: shutil.copyfileobj(source,dest,1024*1024)
                    except Exception:
                        local.unlink(missing_ok=True); raise
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

def safe_local_child(base,name):
    remote_join('/',name)
    if os.name=='nt' and (any(c in name for c in ':*?"<>|') or name.endswith((' ','.')) or Path(name).is_reserved()): raise ValueError(f'Unsupported Windows name: {name}')
    return Path(base)/name
