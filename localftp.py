from __future__ import annotations
import os, sys, json, time, uuid, threading, queue, posixpath, shutil, tkinter as tk, ftplib, logging, tempfile
from tkinter import ttk, messagebox, simpledialog, filedialog
from pathlib import Path
from collections import deque
from resilience import Resilient, transient, connection_lost
from discovery import scan, suggested_network
from device_icons import make_icons
from transfer_stats import Batch, plan_job, Work
from remote_move import move_items
from modern_ui import decorate, file_icons, TabStrip, dark_titlebar, apply_scale, set_fast_rendering
from mouse_nav import MouseNavigation
from external_drop import ExternalDrop, upload_groups
from backend import FTP, SFTP, Entry, Cancelled, remote_join, remote_parent, local_entries, upload_tree, download_tree, safe_local_child

DEVICE_ICONS={'Computer':'PC','PS1':'P1','PS2':'P2','PS3':'P3','PS4':'P4','PS5':'P5','PS Vita':'VI','PSP':'PS','Xbox':'XB','Xbox 360':'36','Switch':'SW','Wii':'WI','Wii U':'WU','3DS':'3D','DS':'DS','NAS':'HD','Steam Deck':'SD','Linux':'LX','Other':'FT'}
BG='#10141c'; PANEL='#171e29'; FIELD='#222c3a'; LINE='#2d394a'; FG='#e7edf6'; MUTED='#91a0b4'; BLUE='#5c9df5'; GREEN='#68d3a0'; RED='#f08b91'
APP_NAME='LANward'
APP_VERSION='0.10.1'
AUTHOR='by BakAI'
UI_SCALE=85
# Keep the legacy storage and credential namespaces for backwards compatibility.
KEYRING_SERVICE='LocalFTP'
CONFIG=Path(os.environ.get('LOCALAPPDATA',Path.home()/'.config'))/'LocalFTP'; CONFIG.mkdir(parents=True,exist_ok=True)
STATE=CONFIG/'workspace.json'
LOG=CONFIG/'operations.log'
from logging.handlers import RotatingFileHandler
logger=logging.getLogger(APP_NAME); logger.setLevel(logging.INFO)
if not logger.handlers:
    try:
        handler=RotatingFileHandler(LOG,maxBytes=1_000_000,backupCount=2,encoding='utf-8');handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'));logger.addHandler(handler)
    except OSError:logger.addHandler(logging.NullHandler())
def default_profile(name='New connection'):
    return dict(id=uuid.uuid4().hex,name=name,host='',port=21,protocol='FTP',username='anonymous',passive=True,timeout=20,encoding='utf-8',local=str(Path.home()),remote='',remember=False,auto=False,pinned=False,device='Computer',reconnect=True,keepalive=True)
def load():
    try:
        data=json.loads(STATE.read_text(encoding='utf-8')); return data if isinstance(data,dict) else {}
    except (OSError,ValueError): return {}
def save(data):
    tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); os.replace(tmp,STATE)
def size_text(n):
    if n is None: return '—'
    for unit in ('B','KB','MB','GB','TB'):
        if n<1024 or unit=='TB': return f'{n:.0f} {unit}' if unit=='B' else f'{n:.1f} {unit}'
        n/=1024

def set_changed(var,value):
    if var.get()!=value:var.set(value)

def duration(seconds):
    if seconds is None:return '—'
    n=max(1,round(seconds));h,n=divmod(n,3600);m,n=divmod(n,60)
    return f'{h}h {m:02}m' if h else f'{m}m {n:02}s' if m else f'{n}s'

def style(root):
    s=ttk.Style(root); s.theme_use('clam'); root.configure(bg=BG)
    font=('Segoe UI' if os.name=='nt' else 'DejaVu Sans',10)
    root.option_add('*Font',font); root.option_add('*TCombobox*Listbox.background',FIELD); root.option_add('*TCombobox*Listbox.foreground',FG)
    s.configure('.',background=BG,foreground=FG,font=font,bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,fieldbackground=FIELD,insertcolor=FG)
    s.configure('TFrame',background=BG); s.configure('Panel.TFrame',background=PANEL)
    s.configure('TLabel',background=BG,foreground=FG); s.configure('Muted.TLabel',foreground=MUTED); s.configure('Header.TLabel',foreground=MUTED,font=(font[0],9,'bold'))
    s.configure('TButton',background=FIELD,foreground=FG,padding=(10,6),relief='flat',borderwidth=0); s.map('TButton',background=[('active','#394457'),('disabled',PANEL)],foreground=[('disabled','#68717f')])
    s.configure('Accent.TButton',background='#354d77',foreground='#e7efff'); s.map('Accent.TButton',background=[('active','#46669b')])
    s.configure('TEntry',fieldbackground=FIELD,foreground=FG,padding=7); s.configure('TCombobox',fieldbackground=FIELD,foreground=FG,arrowcolor=FG,padding=5); s.map('TCombobox',fieldbackground=[('readonly',FIELD)],foreground=[('readonly',FG)],selectbackground=[('readonly',FIELD)],selectforeground=[('readonly',FG)])
    s.configure('TCheckbutton',background=BG,foreground=FG); s.map('TCheckbutton',background=[('active',BG)])
    s.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=29,borderwidth=0); s.map('Treeview',background=[('selected','#354b70')],foreground=[('selected','#ffffff')]); s.configure('Treeview.Heading',background=FIELD,foreground=MUTED,relief='flat',padding=6); s.map('Treeview.Heading',background=[('active','#303949')])
    s.configure('TNotebook',background=PANEL,borderwidth=0,tabmargins=(6,4,6,0)); s.configure('TNotebook.Tab',background=PANEL,foreground=MUTED,padding=(16,10),borderwidth=0,lightcolor=LINE,darkcolor=LINE,bordercolor=LINE); s.map('TNotebook.Tab',background=[('selected',FIELD),('active','#303949')],foreground=[('selected',FG)])
    s.configure('Horizontal.TProgressbar',background=BLUE,troughcolor=FIELD,borderwidth=0); s.configure('TPanedwindow',background=LINE); s.configure('Vertical.TScrollbar',background=FIELD,troughcolor=PANEL,arrowcolor=MUTED,lightcolor=FIELD,darkcolor=FIELD,bordercolor=PANEL); s.map('Vertical.TScrollbar',background=[('active','#43516a'),('!active',FIELD)]); s.configure('Horizontal.TScrollbar',background=FIELD,troughcolor=PANEL,arrowcolor=MUTED)
    decorate(root,s,font)
    return s

class ProfileDialog(tk.Toplevel):
    def __init__(self,app,p,password):
        super().__init__(app.root); self.title('Connection settings'); self.configure(bg=BG); self.resizable(False,False); self.transient(app.root); self.grab_set(); self.result=None; self.p=p.copy()
        frame=ttk.Frame(self,padding=20); frame.pack(fill='both',expand=True); frame.columnconfigure(1,weight=1)
        self.vars={}; fields=[('name','Tab name'),('device','Device icon'),('protocol','Protocol'),('host','Host / IP'),('port','Port'),('username','Username'),('password','Password'),('local','Local folder'),('remote','Remote start folder'),('encoding','FTP encoding'),('timeout','Timeout (seconds)')]
        ttk.Label(frame,text='CONNECTION PROFILE',style='Header.TLabel').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,12))
        for row,(key,label) in enumerate(fields,1):
            ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w',padx=(0,16),pady=4)
            v=tk.StringVar(value=password if key=='password' else str(p.get(key,''))); self.vars[key]=v
            if key=='device': w=ttk.Combobox(frame,textvariable=v,values=list(DEVICE_ICONS),state='readonly',width=34)
            elif key=='protocol':
                w=ttk.Combobox(frame,textvariable=v,values=['FTP','FTPS','SFTP'],state='readonly',width=34); w.bind('<<ComboboxSelected>>',self.proto)
            elif key=='encoding': w=ttk.Combobox(frame,textvariable=v,values=['utf-8','latin-1','cp1251','cp437'],width=34)
            else: w=ttk.Entry(frame,textvariable=v,width=37,show='•' if key=='password' else '')
            w.grid(row=row,column=1,sticky='ew',pady=4)
        for row,(key,label) in enumerate([('passive','Passive FTP mode'),('remember','Remember password in system keyring (optional)'),('auto','Connect automatically on app launch'),('reconnect','Reconnect automatically after network loss'),('keepalive','Idle health check / keepalive (every 45 seconds)')],len(fields)+1):
            v=tk.BooleanVar(value=p.get(key,False)); self.vars[key]=v; ttk.Checkbutton(frame,text=label,variable=v).grid(row=row,column=0,columnspan=2,sticky='w',pady=4)
        buttons=ttk.Frame(frame); buttons.grid(row=len(fields)+6,column=0,columnspan=2,sticky='e',pady=(14,0)); ttk.Button(buttons,text='Cancel',command=self.destroy).pack(side='left',padx=4); ttk.Button(buttons,text='Save',style='Accent.TButton',command=self.submit).pack(side='left'); self.bind('<Escape>',lambda e:self.destroy()); self.protocol('WM_DELETE_WINDOW',self.destroy)
    def proto(self,event):
        old=self.vars['port'].get(); prot=self.vars['protocol'].get();
        if old in ('21','22',''): self.vars['port'].set('22' if prot=='SFTP' else '21')
        if prot=='SFTP' and self.vars['username'].get()=='anonymous': self.vars['username'].set('')
    def submit(self):
        try:
            p=self.p.copy(); p.update({k:v.get() for k,v in self.vars.items() if k!='password'}); p['host']=p['host'].strip(); p['name']=p['name'].strip() or p['host']; p['port']=int(p['port']); p['timeout']=int(p['timeout']);
            if not p['host'] or '://' in p['host'] or not 1<=p['port']<=65535 or not 1<=p['timeout']<=300: raise ValueError('Enter a host/IP, a valid port and timeout (1–300).')
            import codecs; codecs.lookup(p['encoding'])
            password=self.vars['password'].get()
            if p['remember']:
                try:
                    import keyring; keyring.set_password(KEYRING_SERVICE,p['id'],password)
                except Exception as e: raise ValueError('System keyring is unavailable. Disable Remember password or install optional dependencies.\n'+str(e))
            elif self.p.get('remember'):
                try:
                    import keyring; keyring.delete_password(KEYRING_SERVICE,p['id'])
                except Exception: pass
            self.result=(p,password); self.destroy()
        except Exception as e: messagebox.showerror('Connection settings',str(e),parent=self)

class FilePane(ttk.Frame):
    def __init__(self,parent,session,remote):
        super().__init__(parent,padding=8,style='Card.TFrame'); self.session=session; self.remote=remote; self.entries={}; self.history=[]; self.index=-1; self.path=tk.StringVar(value=''); self.current=''
        top=ttk.Frame(self,style='Panel.TFrame'); top.pack(fill='x',pady=(0,6)); ttk.Label(top,text='REMOTE' if remote else 'LOCAL',image=session.app.file_icons['remote' if remote else 'local'],compound='left',padding=(0,3),style='CardTitle.TLabel').pack(side='left'); ttk.Button(top,text='＋ New folder',command=lambda:session.mkdir(remote)).pack(side='right')
        if remote:ttk.Button(top,text='Move to…',command=session.choose_remote_move).pack(side='right',padx=(0,6))
        nav=ttk.Frame(self,style='Panel.TFrame'); nav.pack(fill='x',pady=(0,6))
        self.nav_buttons=[]
        for text,fn in [('‹',lambda:self.travel(-1)),('›',lambda:self.travel(1)),('↑',self.up),('↻',lambda:self.go(self.current,False))]:
            btn=ttk.Button(nav,text=text,width=2,style='Nav.TButton',command=fn);btn.pack(side='left',padx=(0,3));self.nav_buttons.append(btn)
        for btn in self.nav_buttons:btn.state(['disabled'])
        addr=ttk.Entry(nav,textvariable=self.path); self.address_entry=addr;addr.pack(side='left',fill='x',expand=True); addr.bind('<Return>',lambda e:(self.go(self.path.get()),self.focus_list(),'break')[-1])
        if not remote: ttk.Button(nav,text='…',width=2,style='Nav.TButton',command=self.browse).pack(side='left',padx=(3,0))
        body=ttk.Frame(self,style='Panel.TFrame'); body.pack(fill='both',expand=True); self.tree=ttk.Treeview(body,columns=('size','type'),show='tree headings',selectmode='extended'); self.tree.heading('#0',text='Name'); self.tree.heading('size',text='Size'); self.tree.heading('type',text='Type'); self.tree.column('#0',width=240,minwidth=100); self.tree.column('size',width=90,anchor='e',stretch=False); self.tree.column('type',width=75,stretch=False); scroll=ttk.Scrollbar(body,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=scroll.set); self.tree.pack(side='left',fill='both',expand=True); scroll.pack(side='right',fill='y'); self.tree.tag_configure('even',background='#151c27'); self.tree.tag_configure('odd',background='#18212d'); self.tree.tag_configure('link',foreground=MUTED)
        for col in ('#0','size','type'):self.tree.heading(col,command=lambda c=col:self.sort(c))
        self.sort_col='#0';self.sort_reverse=False;self._row_tags={}
        self.tree.bind('<Double-1>',self.open); self.tree.bind('<Button-3>',self.context); self.tree.bind('<ButtonPress-1>',self.drag_start,add='+'); self.tree.bind('<B1-Motion>',self.drag_motion,add='+'); self.tree.bind('<ButtonRelease-1>',self.drag_end,add='+')
        self.tree.bind('<FocusIn>',lambda e:setattr(session,'active_pane',self))
        for key,fn in [('Return',self.open),('F2',lambda:session.rename(remote)),('Delete',lambda:session.delete(remote)),('F5',lambda:self.go(self.current,False)),('BackSpace',self.up),('Alt-Left',lambda:self.travel(-1)),('Alt-Right',lambda:self.travel(1)),('Control-Shift-n',lambda:session.mkdir(remote))]:
            self.tree.bind('<'+key+'>',lambda e,fn=fn:self.shortcut(fn))
        self.tree.bind('<KeyPress>',self.control_key,add='+')
        self.tree.bind('<Control-a>',self.control_key);self.tree.bind('<Control-c>',self.control_key);self.tree.bind('<Control-x>',self.control_key);self.tree.bind('<Control-v>',self.control_key)
        self.count=tk.StringVar(value='0 items'); self.count_label=ttk.Label(self,textvariable=self.count,style='CardMuted.TLabel');self.count_label.pack(anchor='w',pady=(4,0))
        self._drop_key=None;self._drop_row=None
        self.drop_edges=[tk.Frame(self,bg=BLUE,bd=0,highlightthickness=0,takefocus=0) for _ in range(4)]
        self.tree.tag_configure('drop_target',background='#294c73',foreground='#cbe4ff')
        self.tree.bind('<<TreeviewSelect>>',self.update_selection,add='+')
        self.tree.bind('<Escape>',self.cancel_drag,add='+')
        self.bind('<Unmap>',lambda e:self.clear_drop() if e.widget is self else None,add='+')
    def update_selection(self,event=None):
        if self._drop_key is not None:return
        n=len(self.tree.selection());total=len(self.entries)
        set_changed(self.count,f'{total:,} items' + (f' · {n:,} selected' if n else ''))
    def contains_point(self,x,y):
        px,py=self.winfo_rootx(),self.winfo_rooty()
        return self.winfo_ismapped() and px<=x<px+self.winfo_width() and py<=y<py+self.winfo_height()
    def folder_at(self,x,y):
        t=self.tree;tx,ty=t.winfo_rootx(),t.winfo_rooty()
        if tx<=x<tx+t.winfo_width() and ty<=y<ty+t.winfo_height():
            row=t.identify_row(y-ty);entry=self.entries.get(row)
            if entry and entry.directory and not entry.link:return row,entry
        return None,None
    def drop_destination(self,x,y):
        row,entry=self.folder_at(x,y)
        if entry:return remote_join(self.current,entry.name) if self.remote else str(Path(self.current)/entry.name)
        return self.current
    def show_drop(self,x,y,verb='Upload',same_items=None):
        row,entry=self.folder_at(x,y)
        if same_items is not None and (not entry or entry in same_items):self.clear_drop();return False
        dest=self.drop_destination(x,y);key=(row,dest,verb)
        if key==self._drop_key:return True
        self.clear_drop();self._drop_key=key;self._drop_row=row
        if row and row in self.entries:self.tree.item(row,tags=('drop_target',))
        # Overlay only the 2px perimeter; don't resize or rebuild the pane.
        for edge,kw in zip(self.drop_edges,({'x':0,'y':0,'relwidth':1,'height':2},{'x':0,'rely':1,'y':-2,'relwidth':1,'height':2},{'x':0,'y':0,'width':2,'relheight':1},{'relx':1,'x':-2,'y':0,'width':2,'relheight':1})):
            edge.place(**kw);edge.lift()
        name=entry.name if entry else 'current folder';name=name if len(name)<=35 else name[:32]+'…'
        self.count_label.configure(style='DropHint.TLabel');self.count.set(f'{verb} to {name} · Release to drop')
        return True
    def clear_drop(self):
        if self._drop_key is None:return
        row=self._drop_row;self._drop_key=None;self._drop_row=None
        if row and self.tree.exists(row):self.tree.item(row,tags=self._row_tags.get(row,()))
        for edge in self.drop_edges:edge.place_forget()
        self.count_label.configure(style='CardMuted.TLabel');self.update_selection()
    def cancel_drag(self,event=None):
        self.drag=None;self.tree.configure(cursor='');self.session.clear_drop_hints()
        return 'break' 
    def shortcut(self,fn):
        fn();return 'break'
    def control_key(self,event):
        if not event.state & 4:return
        key=event.keysym.lower()
        if os.name=='nt':key={65:'a',67:'c',86:'v',88:'x'}.get(event.keycode,key)
        if key=='a':self.tree.selection_set(self.tree.get_children());return 'break'
        if key in ('x','c'):return self.session.clip(self,key=='x')
        if key=='v':return self.session.paste(self)
    def focus_list(self):
        self.tree.focus_set()
        if not self.tree.focus() and self.tree.get_children():self.tree.focus(self.tree.get_children()[0])
    def drag_start(self,event):
        self.tree.focus_set();self.session.active_pane=self
        row=self.tree.identify_row(event.y)
        self.drag=(event.x_root,event.y_root,row,self.selected() if row in self.tree.selection() else [self.entries[row]] if row in self.entries else [])
    def drag_motion(self,event):
        if getattr(self,'drag',None) and self.drag[3] and abs(event.x_root-self.drag[0])+abs(event.y_root-self.drag[1])>10:
            self.tree.configure(cursor='fleur')
            x,y=event.x_root,event.y_root;other=self.session.local if self.remote else self.session.remote
            if other.contains_point(x,y) and self.session.drop_ready(other):
                self.clear_drop();other.show_drop(x,y,'Download' if self.remote else 'Upload')
            elif self.contains_point(x,y) and not self.session.busy and (not self.remote or self.session.drop_ready(self)):
                other.clear_drop();self.show_drop(x,y,'Move',self.drag[3])
            else:self.session.clear_drop_hints()
            return 'break' 
    def drag_end(self,event):
        d=getattr(self,'drag',None);self.drag=None;self.tree.configure(cursor='');self.session.clear_drop_hints()
        if not d or not d[3] or abs(event.x_root-d[0])+abs(event.y_root-d[1])<=10:return
        x,y=self.tree.winfo_rootx(),self.tree.winfo_rooty()
        if self.contains_point(event.x_root,event.y_root) and not self.session.busy and (not self.remote or self.session.drop_ready(self)):
            _,entry=self.folder_at(event.x_root,event.y_root)
            if entry and entry.directory and not entry.link and entry not in d[3]:
                if self.remote:self.session.move_remote(self.current,remote_join(self.current,entry.name),d[3])
                else:self.session.local_clip_operation(self.current,str(Path(self.current)/entry.name),d[3],True)
                return 'break'
        target=self.session.local if self.remote else self.session.remote
        x,y=target.winfo_rootx(),target.winfo_rooty()
        if target.contains_point(event.x_root,event.y_root) and self.session.drop_ready(target):
            dest=None
            if target.current:dest=target.drop_destination(event.x_root,event.y_root)
            self.session.transfer(self.remote,items=d[3],destination=dest,ask=False)
            return 'break'
    def context(self,event):
        self.tree.focus_set();self.session.active_pane=self
        item=self.tree.identify_row(event.y)
        if item and item not in self.tree.selection(): self.tree.selection_set(item)
        m=tk.Menu(self,tearoff=0,bg=FIELD,fg=FG,activebackground='#354b70',activeforeground=FG); m.add_command(label='Download' if self.remote else 'Upload',command=lambda:self.session.transfer(self.remote)); 
        m.add_command(label='Cut (Ctrl+X)',command=lambda:self.session.clip(self,True));m.add_command(label='Copy (Ctrl+C)',command=lambda:self.session.clip(self,False));m.add_command(label='Paste (Ctrl+V)',command=lambda:self.session.paste(self),state='normal' if self.session.clipboard else 'disabled');m.add_command(label='Select all (Ctrl+A)',command=lambda:self.tree.selection_set(self.tree.get_children()))
        if self.remote:m.add_command(label='Move to…',command=self.session.choose_remote_move)
        m.add_separator()
        m.add_command(label='Rename',command=lambda:self.session.rename(self.remote)); m.add_command(label='Delete',command=lambda:self.session.delete(self.remote)); m.add_separator(); m.add_command(label='New folder',command=lambda:self.session.mkdir(self.remote)); m.add_command(label='Refresh',command=lambda:self.go(self.current,False)); m.tk_popup(event.x_root,event.y_root)
    def selected(self): return [self.entries[i] for i in self.tree.selection() if i in self.entries]
    def browse(self):
        p=filedialog.askdirectory(initialdir=self.current or str(Path.home()),parent=self); 
        if p:self.go(p)
    def go(self,p,history=True):
        if not p:return
        if self.remote:self.session.remote_list(p,history)
        else:
            try:
                p=str(Path(p).expanduser().resolve()); self.show(p,local_entries(p),history); self.session.profile['local']=p; self.session.app.persist()
            except Exception as e:messagebox.showerror('Local folder',str(e),parent=self)
    def show(self,p,entries,history=True):
        self.clear_drop()
        selected={e.name for e in self.selected()} if p==self.current else set()
        focused=self.entries.get(self.tree.focus());focus_name=focused.name if focused and p==self.current else None
        self.current=p; self.path.set(p)
        if isinstance(history,tuple) and history[0]=='travel':
            i=history[1]
            if 0<=i<len(self.history) and self.history[i]==p:self.index=i
        elif history and (self.index<0 or self.history[self.index]!=p): self.history=self.history[:self.index+1]+[p]; self.index=len(self.history)-1
        elif not history and p in self.history and (self.index<0 or self.history[self.index]!=p): self.index=min((i for i,x in enumerate(self.history) if x==p),key=lambda i:abs(i-self.index))
        # Reconcile by name on refresh. Preserve existing rows, selection and scroll.
        same_path = getattr(self,'_displayed_path',None)==p
        self._displayed_path=p
        old=self.entries if same_path else {}
        old_ids={}
        for i,e in old.items():old_ids.setdefault(e.name,deque()).append(i)
        old_order=self.tree.get_children()
        new={};order=self.sorted_entries(entries)
        keep={i for e in order for i in old_ids.get(e.name,())}
        removed=[i for i in old_order if i not in keep]
        if removed:self.tree.delete(*removed)
        for n,e in enumerate(order):
            i=old_ids[e.name].popleft() if old_ids.get(e.name) else None
            tag=('even' if n%2==0 else 'odd','link' if e.link else 'file')
            if i is None:
                self._row_id=getattr(self,'_row_id',0)+1;i=str(self._row_id)
                self.tree.insert('', 'end',iid=i,**self.row_options(e,tag))
            elif old[i]!=e:
                self.tree.item(i,**self.row_options(e,tag))
            elif self._row_tags.get(i)!=tag:self.tree.item(i,tags=tag)
            new[i]=e
        leftover=[i for i in self.tree.get_children() if i not in new]
        if leftover:self.tree.delete(*leftover)
        ids=tuple(new)
        if self.tree.get_children()!=ids:self.tree.set_children('',*ids)
        self.entries=new;self._row_tags={i:('even' if n%2==0 else 'odd','link' if e.link else 'file') for n,(i,e) in enumerate(new.items())}
        if not same_path:self.tree.yview_moveto(0)
        chosen=tuple(i for i,e in new.items() if e.name in selected)
        if set(self.tree.selection())!=set(chosen):self.tree.selection_set(chosen)
        for i,e in new.items():
            if e.name==focus_name and self.tree.focus()!=i:self.tree.focus(i);break
        self.update_selection();self.update_headings();self.update_navigation()
    def row_options(self,e,tag):
        return dict(text=e.name,image=self.session.app.file_icons['folder' if e.directory else 'file'],values=('—' if e.directory else size_text(e.size),'Link' if e.link else 'Folder' if e.directory else 'File'),tags=tag)
    def sorted_entries(self,entries):
        # Stable name tie-break, folders always first.
        def key(e):
            return e.name.casefold() if self.sort_col=='#0' else (e.size if e.size is not None else -1) if self.sort_col=='size' else ('Link' if e.link else 'Folder' if e.directory else 'File',e.name.casefold())
        out=sorted(entries,key=lambda e:e.name.casefold());out.sort(key=key,reverse=self.sort_reverse);out.sort(key=lambda e:not e.directory);return out
    def sort(self,col):
        self.sort_reverse=not self.sort_reverse if self.sort_col==col else False;self.sort_col=col;self.order()
    def order(self):
        by_object={id(e):i for i,e in self.entries.items()}
        ids=tuple(by_object[id(e)] for e in self.sorted_entries(self.entries.values()))
        if self.tree.get_children()!=ids:self.tree.set_children('',*ids)
        for n,i in enumerate(ids):
            tag=('even' if n%2==0 else 'odd','link' if self.entries[i].link else 'file')
            if self._row_tags.get(i)!=tag:self.tree.item(i,tags=tag);self._row_tags[i]=tag
        self.update_headings()
    def update_headings(self):
        for c,name in (('#0','Name'),('size','Size'),('type','Type')):
            text=name+('  ▾' if self.sort_reverse else '  ▴') if c==self.sort_col else name
            if self.tree.heading(c,'text')!=text:self.tree.heading(c,text=text)
    def update_navigation(self):
        ready=bool(self.current) and (not self.remote or self.session.connected)
        parent=remote_parent(self.current) if self.remote and self.current else str(Path(self.current).parent) if self.current else ''
        for button,enabled in zip(self.nav_buttons,(ready and self.index>0,ready and self.index<len(self.history)-1,ready and parent!=self.current,ready)):
            button.state(['!disabled'] if enabled else ['disabled'])
    def travel(self,delta):
        i=self.index+delta
        if 0<=i<len(self.history): self.go(self.history[i],('travel',i))
    def up(self):
        if self.current:self.go(remote_parent(self.current) if self.remote else str(Path(self.current).parent))
    def open(self,event=None):
        if event is not None and getattr(event,'num',None)==1:
            row=self.tree.identify_row(event.y)
            if not row:return 'break'
            self.tree.selection_set(row);self.tree.focus(row)
        items=self.selected()
        if len(items)==1 and items[0].directory and not items[0].link:
            self.go(remote_join(self.current,items[0].name) if self.remote else str(Path(self.current)/items[0].name))
        elif len(items)==1 and not items[0].link and self.remote:self.session.transfer(True,items)
        return 'break'

class Session(ttk.Frame):
    def __init__(self,app,p,password=''):
        super().__init__(app.notebook); self.app=app; self.profile=p; self.password=password; self.adapter=None; self.connected=False; self.busy=False; self.cancel=threading.Event(); self.closed=False; self.pending=deque(); self.failed=[]; self.current_job=None; self.retry_after=None; self.retry_count=0; self.want_connection=False; self.disconnect_requested=False; self.last_activity=time.monotonic(); self.queue_paused=False; self.status=tk.StringVar(value='Disconnected'); self.progress=tk.DoubleVar(value=0); self.detail=tk.StringVar(value='No active transfer'); self.url=tk.StringVar(); self.remote_clipboard=None; self.clipboard=None;self.active_pane=None;self.operation=None;self.last_errors=[]; self.batch=Batch();self.plan_requests=queue.SimpleQueue();self._stats_dirty=False;self._last_stats_render=0.;self.update_url()
        header=ttk.Frame(self,padding=(8,5,8,3)); header.pack(fill='x'); self.connection_dot=ttk.Label(header,text='●',style='Offline.TLabel');self.connection_dot.pack(side='left',padx=(2,8));ttk.Label(header,textvariable=self.url,style='Address.TLabel').pack(side='left',fill='x',expand=True); self.connect_btn=ttk.Button(header,text='Connect',style='Accent.TButton',command=self.toggle); self.connect_btn.pack(side='right',padx=(6,0)); ttk.Button(header,text='⚙  Settings',command=lambda:app.edit(self)).pack(side='right')
        panes=ttk.Panedwindow(self,orient='horizontal'); panes.pack(fill='both',expand=True,padx=8,pady=4); self.local=FilePane(panes,self,False); self.remote=FilePane(panes,self,True); panes.add(self.local,weight=1); panes.add(self.remote,weight=1)
        actions=ttk.Frame(self,padding=(8,3)); actions.pack(fill='x'); ttk.Button(actions,text='Upload →',style='Accent.TButton',command=lambda:self.transfer(False)).pack(side='left'); ttk.Button(actions,text='← Download',command=lambda:self.transfer(True)).pack(side='left',padx=6); ttk.Label(actions,text='Drag files to the destination panel',style='Muted.TLabel').pack(side='left',padx=8); ttk.Button(actions,text='Cancel current',command=self.cancel.set).pack(side='right'); self.queue_btn=ttk.Button(actions,text='Queue',command=self.queue_dialog);self.queue_btn.pack(side='right',padx=4)
        footer=ttk.Frame(self,padding=8,style='Card.TFrame'); self.queue_label=tk.StringVar(value='No active transfer');self.overall=tk.DoubleVar(value=0);self.overall_text=tk.StringVar(value='—');self.metrics={k:tk.StringVar(value='—') for k in ('Files','Completed','Remaining','Transferred','Avg. speed','ETA')}
        footer.columnconfigure(0,weight=5,uniform='dash');footer.columnconfigure(2,weight=4,uniform='dash')
        left=ttk.Frame(footer,style='Panel.TFrame');left.grid(row=0,column=0,sticky='nsew',padx=(0,14));right=ttk.Frame(footer,style='Panel.TFrame');right.grid(row=0,column=2,sticky='nsew',padx=(14,0));ttk.Separator(footer,orient='vertical').grid(row=0,column=1,sticky='ns')
        ttk.Label(left,text='Current file',style='CardTitle.TLabel').pack(anchor='w');ttk.Label(left,textvariable=self.detail,style='CardMuted.TLabel',wraplength=440).pack(anchor='w',pady=(3,3));ttk.Progressbar(left,variable=self.progress,maximum=100,style='File.Horizontal.TProgressbar').pack(fill='x');ttk.Label(left,text='Overall progress',style='CardTitle.TLabel').pack(anchor='w',pady=(8,0));ttk.Label(left,textvariable=self.overall_text,style='CardMuted.TLabel').pack(anchor='w',pady=(3,3));ttk.Progressbar(left,variable=self.overall,maximum=100,style='Overall.Horizontal.TProgressbar').pack(fill='x')
        ttk.Label(right,text='Transfer summary',style='CardTitle.TLabel').grid(row=0,column=0,columnspan=3,sticky='w',pady=(0,8));
        for i,(key,var) in enumerate(self.metrics.items()):
            r,c=divmod(i,3);right.columnconfigure(c,weight=1);cell=ttk.Frame(right,style='Panel.TFrame');cell.grid(row=r+1,column=c,sticky='nsew',padx=(0,8),pady=(2,4));ttk.Label(cell,text=key,style='CardMuted.TLabel').pack(anchor='w');ttk.Label(cell,textvariable=var,style='Metric.TLabel').pack(anchor='w',pady=(3,0))
        bar=ttk.Frame(self,padding=(8,4));ttk.Label(bar,textvariable=self.status).pack(side='left');ttk.Label(bar,textvariable=self.queue_label,style='Muted.TLabel').pack(side='left',padx=12);self.protocol_label=ttk.Label(bar,style='Muted.TLabel');self.protocol_label.pack(side='right');self.update_url()
        panes.pack_forget();actions.pack_forget();bar.pack(side='bottom',fill='x');footer.pack(side='bottom',fill='x',padx=8,pady=(3,0));actions.pack(side='bottom',fill='x');panes.pack(fill='both',expand=True,padx=8,pady=4)
        self.local.go(p['local'] if Path(p['local']).is_dir() else str(Path.home())); self.remote.path.set(p['remote'] or '/')
    def drop_ready(self,target):
        return bool(self.connected and self.remote.current and target.current and self.operation!='Reading remote folder…' and not self.closed and not self.disconnect_requested)
    def clear_drop_hints(self):
        self.local.clear_drop();self.remote.clear_drop()
    def update_url(self):
        p=self.profile; self.url.set(f"{p['protocol'].lower()}://{p['host'] or 'not configured'}:{p['port']}")
        if hasattr(self,'protocol_label'):self.protocol_label.configure(text=p['protocol']+(' · Passive · Binary' if p['protocol']!='SFTP' and p['passive'] else ' · Active · Binary' if p['protocol']!='SFTP' else ' · SSH'))
    def emit(self,event,*args):self.app.events.put((self,event,args))
    def trust(self,host,typ,fp):
        evt=threading.Event(); result=[]; self.emit('trust',host,typ,fp,evt,result)
        if not evt.wait(180):return False
        return bool(result and result[0])
    def set_connection_state(self,online):
        self.connected=bool(online)
        text='Disconnect' if online else 'Connect';style='Online.TLabel' if online else 'Offline.TLabel'
        if self.connect_btn.cget('text')!=text:self.connect_btn.configure(text=text)
        if self.connection_dot.cget('style')!=style:self.connection_dot.configure(style=style)
        self.remote.update_navigation()
        if not online:self.clear_drop_hints()
    def run(self,label,fn):
        if self.busy:
            self.status.set('Busy · wait for the current operation');return
        self.busy=True;self.operation=label;self.last_activity=time.monotonic();self.cancel.clear();self.status.set(label);self.app.refresh_tabs()
        def job():
            try:
                fn()
                # A transfer or metadata operation may catch its own failure.
                # Always publish the actual control-session state at completion.
                if self.disconnect_requested or self.cancel.is_set() and label!='Local file operation…':
                    if self.adapter:self.adapter.close();self.adapter=None
                self.emit('done',bool(self.adapter and self.adapter.inner))
            except Exception as e:
                cancelled=isinstance(e,Cancelled) or self.disconnect_requested
                lost=connection_lost(e) or cancelled or not self.adapter or not self.adapter.inner
                if lost and self.adapter:self.adapter.close();self.adapter=None
                logger.warning('%s: %s: %s',self.profile['name'],label,str(e) or type(e).__name__)
                self.emit('error','Operation cancelled. Check partial uploads.' if cancelled else str(e) or type(e).__name__,lost and connection_lost(e),cancelled,lost)
        threading.Thread(target=job,daemon=True).start()
    def check(self):
        if self.cancel.is_set():raise Cancelled()
    def ensure(self):
        self.check()
        if self.adapter is None:
            p=self.profile.copy();p['_known_hosts']=str(CONFIG/'known_hosts')
            self.adapter=Resilient(lambda:SFTP(p,self.password,self.trust) if p['protocol']=='SFTP' else FTP(p,self.password),self.check,lambda msg:self.emit('notice',msg),3 if p.get('reconnect',True) else 0)
        if self.adapter.inner is None:
            start=self.adapter.connect();self.emit('connected');return start
        return None
    def connect_session(self):
        if self.busy or self.closed:return
        self.want_connection=True;self.disconnect_requested=False;self.cancel_retry();self.connect_btn.configure(text='Cancel connect')
        def fn():
            start=self.ensure();path=self.remote.current or self.profile['remote'] or start or '/'
            try:self.emit('listing',*self.adapter.list(path),True)
            except ftplib.error_perm:
                if not start or path==start:raise
                self.emit('listing',*self.adapter.list(start),True);self.emit('notice','Saved folder unavailable; opened server root')
        self.run('Connecting…',fn)
    def toggle(self):
        if self.connected or self.want_connection and (self.busy or self.retry_after is not None):
            self.want_connection=False;self.disconnect_requested=True;self.queue_paused=True;self.cancel_retry();self.retry_count=0
            if self.busy:
                self.cancel.set();self.status.set('Disconnecting…');return
            if self.adapter:self.adapter.close();self.adapter=None
            self.set_connection_state(False);self.status.set('Disconnected');self.app.refresh_tabs();return
        if self.busy:return
        if not self.profile['host']:self.app.edit(self);return
        self.retry_count=0;self.queue_paused=False;self.connect_session()
    def cancel_retry(self):
        if self.retry_after is not None:self.after_cancel(self.retry_after);self.retry_after=None
    def schedule_retry(self):
        if self.closed or not self.want_connection or not self.profile.get('reconnect',True) or self.retry_after is not None:return False
        if self.retry_count>=3:
            self.status.set('Offline · automatic retries exhausted');self.connect_btn.configure(text='Connect');return False
        self.retry_count+=1;self.status.set(f'Reconnecting ({self.retry_count}/3)…');self.connect_btn.configure(text='Cancel reconnect')
        def go():
            self.retry_after=None
            if not self.closed and not self.connected and not self.busy and self.want_connection:self.connect_session()
        self.retry_after=self.after(2000*self.retry_count,go);return True
    def remote_list(self,path,history=True):
        self.want_connection=True;self.disconnect_requested=False;self.cancel_retry()
        def fn():
            self.ensure(); self.emit('listing',*self.adapter.list(path),history)
        if not self.profile['host']:self.app.edit(self);return
        self.run('Reading remote folder…',fn)
    def transfer(self,download,items=None,destination=None,source=None,ask=True):
        pane=self.remote if download else self.local; items=list(items if items is not None else pane.selected())
        if not items or not self.remote.current or not self.local.current:return
        remote=(source or self.remote.current) if download else (destination or self.remote.current); local=Path((destination or self.local.current) if download else (source or self.local.current))
        ans=False if not ask else messagebox.askyesnocancel('Transfer files',f"{'Download' if download else 'Upload'} {len(items)} item(s)?\n\nYes — allow overwriting existing files\nNo — skip existing files and report them\nCancel — do not transfer",parent=self)
        if ans is None:return
        self.enqueue_jobs([dict(download=download,items=items,remote=remote,local=local,overwrite=ans)])
    def enqueue_jobs(self,jobs):
        if not jobs:return
        self.want_connection=True; self.disconnect_requested=False; self.queue_paused=False;self.item_summary=False;self.last_errors=[]
        if not self.current_job and not self.pending and not self.failed:self.batch=Batch()
        for job in jobs:
            job['id']=uuid.uuid4().hex
            self.pending.append(job);self.batch.add(job['id']);self.plan_requests.put(job)
        self.update_queue();self.next_job()
    def external_upload(self,paths,destination):
        # A drop is always a copy, never a move or an implicit overwrite.
        groups,errors=upload_groups(paths)
        jobs=[dict(download=False,items=items,remote=destination,local=parent,overwrite=False) for parent,items in groups]
        self.enqueue_jobs(jobs)
        if errors:
            logger.warning('External drop skipped: %s','; '.join(errors))
            self.show_errors(errors)
    def update_queue(self):
        self.queue_btn.configure(text=f'Queue ({len(self.pending)+len(self.failed)+(1 if self.current_job else 0)})');self.render_stats()
    def render_stats(self):
        self._last_stats_render=time.monotonic();self._stats_dirty=False
        if getattr(self,'item_summary',False) or self.operation=='Moving on device…' or self.operation=='Copying on device…' or self.operation=='Local file operation…':return
        x=self.batch.snapshot(); fmt=lambda n:'—' if n is None else str(n)
        set_changed(self.metrics['Files'],fmt(x['total_files']) if not x['counting'] and not x['scan_issues'] else f"{x['known_files']}+")
        set_changed(self.metrics['Completed'],str(x['completed']));set_changed(self.metrics['Remaining'],fmt(x['remaining']));set_changed(self.metrics['Transferred'],f"{size_text(x['done'])} / {size_text(x['total'])}");set_changed(self.metrics['Avg. speed'],size_text(x['speed'])+'/s' if x['speed']>0 else '—');set_changed(self.metrics['ETA'],duration(x['eta']))
        set_changed(self.overall,x['percent'] or 0);set_changed(self.overall_text,f"{size_text(x['done'])} / {size_text(x['total'])}  ·  "+(f"{x['percent']:.1f}%" if x['percent'] is not None else 'Calculating totals…' if x['counting'] else 'Incomplete scan' if x['scan_issues'] else 'Unknown total size'))
        set_changed(self.queue_label,f"{x['completed']} / {fmt(x['total_files'])} files · {len(self.pending)} waiting · {len(self.failed)} failed jobs · {x['failed_files']} failed files")
        if self.batch.active and self.batch.file:
            name,total,n=self.batch.file; pct=min(100,100*n/total) if total else 0;set_changed(self.progress,pct);set_changed(self.detail,f"{name}  ·  {size_text(n)} / {size_text(total)}  ·  {size_text(self.batch.file_speed)}/s  ·  {pct:.1f}%" if total else f"{name}  ·  {size_text(n)} / {size_text(total)}")
    def prepare_waiting(self,current):
        # One control connection per tab: inspect queued jobs at safe file boundaries.
        while True:
            try:j=self.plan_requests.get_nowait()
            except queue.Empty:return
            if j is current or j.get('removed'):continue
            try:
                work=plan_job(self.adapter,j,self.check);self.emit('batchplan',j['id'],work)
            except Cancelled:raise
            except Exception as exc:
                if connection_lost(exc):raise
                # next_job performs its own fresh preflight and reports errors
    def next_job(self):
        if self.busy or not self.pending or self.closed or self.queue_paused:return
        job=self.pending.popleft();self.item_summary=False;self.last_errors=[];self.current_job=job;self.batch.start(job['id']);self.update_queue();self.progress.set(0);self.detail.set('Counting files and bytes…')
        download=job['download']
        visible=self.remote.current
        def fn():
            self.ensure();errors=[];work=plan_job(self.adapter,job,self.check,errors=errors);completed_paths=job.setdefault('completed_paths',set());work=[w for w in work if w.entry.directory or (w.remote,str(w.local)) not in completed_paths];self.emit('batchplan',job['id'],work);self.emit('scanissues',job['id'],len(errors));self.prepare_waiting(job)
            blocked=[];failed_work=[]
            lost=False
            for i,w in enumerate(work):
                self.check();e,r,l=w.entry,w.remote,w.local
                try:
                    if any(parent==l or parent in l.parents for parent in blocked):raise IOError('Parent directory could not be prepared')
                    if l.is_symlink():raise ValueError(f'Symbolic link skipped: {l}')
                    if e.directory:
                        if download:l.mkdir(exist_ok=True)
                        else:self.adapter.ensure_dir(r)
                    else:
                        if download:download_tree(self.adapter,e,r,l,self.check,self.report,job['overwrite'])
                        else:upload_tree(self.adapter,l,r,self.check,self.report,job['overwrite'])
                        completed_paths.add((r,str(l)));self.emit('filecomplete',l.stat().st_size)
                except Cancelled:raise
                except Exception as exc:
                    errors.append(f'{r}: {exc}');failed_work.append(w)
                    if e.directory:blocked.append(l)
                    else:self.emit('filefailed',e.name,e.size)
                    if connection_lost(exc):
                        self.adapter.close();lost=True
                        errors.append(f'Connection lost; {len(work)-i-1} remaining entries not attempted. Retry failed job to continue.');self.emit('connectionstate',False);break
                self.prepare_waiting(job)
            job['errors']=errors;job['failed_work']=failed_work
            self.emit('transferresult',errors)
            try:
                if visible and not lost:self.emit('listing',*self.adapter.list(visible),False)
            except Exception as e:
                if connection_lost(e):self.adapter.close()
                self.emit('notice','Refresh failed: '+str(e))
        self.run('Downloading…' if download else 'Uploading…',fn)
    def retry_job(self,job,overwrite):
        job['overwrite']=overwrite;self.failed.remove(job);self.batch.retry(job['id']);self.pending.append(job);self.plan_requests.put(job)
    def queue_dialog(self):
        d=tk.Toplevel(self);d.title('Transfer queue');d.configure(bg=BG);d.geometry('560x320');d.transient(self.app.root)
        f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        t=ttk.Treeview(f,columns=('state','direction','items'),show='headings');t.pack(fill='both',expand=True)
        for col,w in [('state',95),('direction',105),('items',300)]:t.heading(col,text=col.title());t.column(col,width=w)
        def refresh():
            t.delete(*t.get_children())
            for state,jobs in [('Active',[self.current_job] if self.current_job else []),('Waiting',self.pending),('Failed',self.failed)]:
                for i,j in enumerate(jobs):t.insert('','end',iid=f'{state}:{j["id"]}',values=(state,'Download' if j['download'] else 'Upload',', '.join(e.name for e in j['items'])))
        def remove():
            for item in reversed(t.selection()):
                state,jid=item.split(':');jobs=self.pending if state=='Waiting' else self.failed if state=='Failed' else []
                for j in list(jobs):
                    if j['id']==jid:jobs.remove(j);j['removed']=True;self.batch.remove(jid);break
            self.update_queue();refresh()
        def retry():
            for item in reversed(t.selection()):
                state,jid=item.split(':');j=next((j for j in self.failed if j['id']==jid),None)
                if state=='Failed' and j is not None:
                    choice=messagebox.askyesnocancel('Retry job','Retry failed job?\nYes: allow overwrite; No: report existing files as conflicts.',parent=d)
                    if choice is not None:self.retry_job(j,choice)
            self.queue_paused=False;self.update_queue();self.next_job();refresh()
        def resume():self.queue_paused=False;self.next_job();refresh()
        def details():
            errors=[e for j in self.failed for e in j.get('errors',[])] or self.last_errors
            self.show_errors(errors or ['No recorded errors.'])
        row=ttk.Frame(f);row.pack(fill='x',pady=(8,0));ttk.Button(row,text='Errors',command=details).pack(side='right');ttk.Button(row,text='Refresh',command=refresh).pack(side='left');ttk.Button(row,text='Remove selected',command=remove).pack(side='left',padx=4);ttk.Button(row,text='Retry failed',command=retry).pack(side='left');ttk.Button(row,text='Run waiting',command=resume).pack(side='left',padx=4);refresh()
    def report(self,name,total):
        last=0.;done=0;self.emit('filestart',name,total)
        def absolute(n):
            nonlocal done,last
            self.check();now=time.monotonic();reset=n<done;done=n
            if reset or now-last>=.15 or (total is not None and done>=total):last=now;self.emit('fileprogress',done)
        def cb(n):absolute(done+n)
        cb.absolute=absolute
        return cb
    def show_errors(self,errors):
        d=tk.Toplevel(self);d.title('Operation report');d.geometry('720x360');d.transient(self.app.root)
        ttk.Label(d,text=f'{len(errors)} issue(s) · {LOG}',wraplength=680).pack(anchor='w',padx=8,pady=4)
        t=tk.Text(d,bg=PANEL,fg=FG,wrap='word');t.pack(fill='both',expand=True,padx=8,pady=4);t.insert('1.0','\n\n'.join(errors));t.configure(state='disabled')
        ttk.Button(d,text='Close',command=d.destroy).pack(pady=8)
    def clip(self,pane,cut):
        items=pane.selected()
        if items and pane.current:
            self.clipboard=(pane.remote,pane.current,list(items),cut)
            self.remote_clipboard=(pane.current,list(items)) if pane.remote and cut else None
            self.status.set(f'{len(items)} item(s) '+('cut' if cut else 'copied')+' · Ctrl+V to paste')
        return 'break'
    def paste(self,pane):
        if not self.clipboard:return 'break'
        remote,source,items,cut=self.clipboard
        if remote!=pane.remote:
            if cut:messagebox.showinfo('Move','Cross-device cut is not supported. Copy, verify, then delete the source manually.',parent=self)
            else:self.transfer(remote,items,source=source,destination=pane.current)
        elif remote:
            if cut:self.move_remote(source,pane.current,items,clipboard=True)
            else:self.copy_remote(source,pane.current,items)
        else:self.local_clip_operation(source,pane.current,items,cut,clipboard=True)
        return 'break'
    def cut_remote(self):return self.clip(self.remote,True)
    def paste_remote(self):return self.paste(self.remote)
    def item_operation(self,label,items,fn,refresh,clipboard=False):
        if self.busy or not items:return
        self.item_summary=False;self.progress.set(0);self.overall.set(0);self.last_errors=[];self.overall_text.set(f'0 / {len(items)} items');self.detail.set('Preparing operation…');self.metrics['Files'].set(str(len(items))+' items');self.metrics['Completed'].set('0');self.metrics['Remaining'].set(str(len(items)));self.metrics['Transferred'].set('—');self.metrics['Avg. speed'].set('—');self.metrics['ETA'].set('—')
        def work():
            failures=[];completed=0;remaining=list(items);last_progress=-1.;processed=0
            for i,e in enumerate(items):
                if self.cancel.is_set():failures.append('Cancelled; remaining items were not processed.');break
                now=time.monotonic()
                if now-last_progress>=.15:
                    self.emit('itemprogress',e.name,completed,i,len(items),len(failures));last_progress=now
                processed=i+1
                try:fn(e);completed+=1;remaining.remove(e)
                except Cancelled:failures.append('Cancelled; check the last item and retry remaining items.');break
                except Exception as exc:
                    failures.append(f'{e.name}: {exc}')
                    if connection_lost(exc):
                        if self.adapter:self.adapter.close()
                        self.emit('connectionstate',False);failures.append('Connection lost; remaining items not attempted.');break
            if items:self.emit('itemprogress',e.name,completed,processed,len(items),len(failures))
            try:
                if self.adapter is None or self.adapter.inner is not None or label=='Local file operation…':refresh()
            except Exception as e:failures.append('Refresh: '+str(e))
            self.emit('itemresult',completed,len(items),failures,clipboard,remaining)
        self.run(label,work)
    def local_clip_operation(self,source,destination,items,cut,clipboard=False):
        if not source or not destination:return
        def action(e):
            a=safe_local_child(source,e.name);b=safe_local_child(destination,e.name)
            if a.is_symlink() or b.is_symlink() or b.exists():raise FileExistsError(f'Unsafe or existing destination: {b}')
            if a.resolve()==b.resolve() or a.resolve() in b.resolve().parents:raise ValueError('Cannot copy/move into itself')
            if cut:shutil.move(str(a),str(b))
            elif a.is_dir():shutil.copytree(a,b,symlinks=True)
            else:shutil.copy2(a,b)
        if self.busy:return
        if not messagebox.askyesno('Local files',f'{"Move" if cut else "Copy"} {len(items)} item(s) to {destination}?',parent=self):return
        self.item_operation('Local file operation…',items,action,lambda:self.emit('localrefresh'),clipboard and cut)
    def copy_remote(self,source,destination,items):
        if not self.connected or self.busy:return
        if not messagebox.askyesno('Copy on device','Copy via temporary files on this PC? Existing names will not be overwritten.',parent=self):return
        visible=self.remote.current
        def action(e):
            self.ensure();src=remote_join(source,e.name);dst=remote_join(destination,e.name)
            if posixpath.normpath(src).casefold()==posixpath.normpath(dst).casefold():raise ValueError('Same destination')
            if e.directory and posixpath.normpath(dst).casefold().startswith(posixpath.normpath(src).casefold().rstrip('/')+'/'):raise ValueError('Cannot copy into itself')
            if any(x.name.casefold()==e.name.casefold() for x in self.adapter.list(destination)[1]):raise FileExistsError(dst)
            with tempfile.TemporaryDirectory(prefix='LANward-copy-') as tmp:
                local=safe_local_child(tmp,e.name);download_tree(self.adapter,e,src,local,self.check,self.report,False);upload_tree(self.adapter,local,dst,self.check,self.report,False)
        self.item_operation('Copying on device…',items,action,lambda:self.emit('listing',*self.adapter.list(visible),False))
    def choose_remote_move(self):
        items=self.remote.selected()
        if not items or not self.connected or self.busy:return
        dest=simpledialog.askstring('Move to remote folder','Destination folder on this device:',initialvalue=self.remote.current,parent=self)
        if dest:self.move_remote(self.remote.current,dest,items)
    def move_remote(self,source,destination,items,clipboard=False):
        if not self.connected or self.busy or not items:return
        if not messagebox.askyesno('Move on device',f'Move {len(items)} item(s) to {destination}?\nExisting names will not be overwritten. No file data is transferred to this computer.',parent=self):return
        visible=self.remote.current
        def action(e):
            self.ensure();move_items(self.adapter,source,destination,[e],self.check)
        self.item_operation('Moving on device…',items,action,lambda:self.emit('listing',*self.adapter.list(visible),False),clipboard)
    def mkdir(self,remote):
        pane=self.remote if remote else self.local
        if not pane.current:return
        name=simpledialog.askstring('New folder','Folder name:',parent=self)
        if not name:return
        self.mutate(remote,'Creating folder…',lambda a,base: a.mkdir(remote_join(base,name)),lambda base:safe_local_child(base,name).mkdir())
    def rename(self,remote):
        pane=self.remote if remote else self.local; items=pane.selected()
        if len(items)!=1:return
        old=items[0].name; new=simpledialog.askstring('Rename','New name:',initialvalue=old,parent=self)
        if not new or new==old:return
        def rr(a,base):
            _,entries=a.list(base)
            if any(e.name==new for e in entries):raise FileExistsError(new)
            a.rename(remote_join(base,old),remote_join(base,new))
        def lr(base):
            target=safe_local_child(base,new)
            if target.exists() or target.is_symlink():raise FileExistsError(str(target))
            safe_local_child(base,old).rename(target)
        self.mutate(remote,'Renaming…',rr,lr)
    def delete(self,remote):
        pane=self.remote if remote else self.local; items=pane.selected()
        if not items or not messagebox.askyesno('Delete',f'Permanently delete {len(items)} item(s)? Selected folders and all their contents will be deleted.',parent=self):return
        def rd(a,base):
            def remove(e,path,depth=0):
                self.check()
                if depth>128:raise ValueError('Directory nesting too deep')
                if e.directory and not e.link:
                    for child in a.list(path)[1]:remove(child,remote_join(path,child.name),depth+1)
                a.delete(path,e.directory and not e.link)
            for e in items:remove(e,remote_join(base,e.name))
        def ld(base):
            for e in items:
                p=safe_local_child(base,e.name); shutil.rmtree(p) if e.directory and not e.link else p.unlink()
        self.mutate(remote,'Deleting…',rd,ld)
    def mutate(self,remote,label,rf,lf):
        pane=self.remote if remote else self.local; base=pane.current
        if not base:return
        if remote:
            if not self.connected:return
            def fn():
                self.ensure()
                try:rf(self.adapter,base)
                except Exception as exc:
                    if connection_lost(exc):raise
                    try:self.emit('listing',*self.adapter.list(base),False)
                    except Exception as refresh_exc:
                        if connection_lost(refresh_exc):self.adapter.close()
                    raise
                else:self.emit('listing',*self.adapter.list(base),False)
            self.run(label,fn)
        else:
            try:lf(base); pane.go(base,False)
            except Exception as e:messagebox.showerror(label,str(e),parent=self)

class App:
    def __init__(self,root):
        self.root=root;root.report_callback_exception=lambda typ,value,tb:logger.error('Tk callback failed',exc_info=(typ,value,tb)); self.events=queue.Queue(); self.sessions=[]; self.loading=True; root.title(f'{APP_NAME} {APP_VERSION}'); root.geometry('1200x780'); root.minsize(840,500); data=load(); style(root); set_fast_rendering(root,True);apply_scale(root,UI_SCALE); self.icons=make_icons(root);self.file_icons=file_icons(root);root.iconphoto(True,self.file_icons['brand_large'],self.file_icons['brand']);dark_titlebar(root)
        top=ttk.Frame(root,padding=(10,7),style='Panel.TFrame'); top.pack(fill='x'); tk.Label(top,text=' '+APP_NAME,image=self.file_icons['brand'],compound='left',bg=PANEL,fg=FG,font=('Segoe UI' if os.name=='nt' else 'DejaVu Sans',14,'bold')).pack(side='left'); tk.Label(top,text='  '+AUTHOR,bg=PANEL,fg=MUTED).pack(side='left'); ttk.Button(top,text='+ New connection',style='Accent.TButton',command=self.new).pack(side='right'); ttk.Button(top,text='Restore closed tab',command=self.restore).pack(side='right',padx=6); ttk.Button(top,text='Discover LAN',command=self.discover).pack(side='right')
        self.tabs=TabStrip(root,self);self.tabs.pack(fill='x',padx=8,pady=(4,0));self.notebook=ttk.Notebook(root,style='Browser.TNotebook');self.notebook.pack(fill='both',expand=True,padx=5,pady=(0,5));self.notebook.bind('<<NotebookTabChanged>>',self.on_tab_changed)
        self.closed_profiles=data.get('closed',[]); self.empty=ttk.Frame(self.notebook,padding=35); ttk.Label(self.empty,text='Your devices, in one workspace',font=('Segoe UI' if os.name=='nt' else 'DejaVu Sans',18,'bold')).pack(pady=(65,12)); ttk.Label(self.empty,text='Create a connection for your console, computer or NAS.',style='Muted.TLabel').pack(pady=8); ttk.Button(self.empty,text='+ New connection',style='Accent.TButton',command=self.new).pack(pady=12)
        for p in data.get('profiles',[]):
            try:
                base=default_profile(); base.update(p)
                if not data.get('v08_health_defaults') and base.get('reconnect',True):base['keepalive']=True
                self.add(base,self.get_password(base),False)
            except Exception:continue
        if not self.sessions:self.show_empty()
        else:
            try:self.notebook.select(self.sessions[int(data.get('active',0))])
            except (ValueError,IndexError):pass
        apply_scale(root,UI_SCALE);self.loading=False; self.refresh_tabs(); self.root.protocol('WM_DELETE_WINDOW',self.shutdown); self.root.bind('<Control-t>',lambda e:self.new()); self.root.bind('<Control-w>',lambda e:self.close_active());self.root.bind('<Control-Shift-T>',lambda e:(self.restore(),'break')[1]);self.root.bind('<Control-l>',self.focus_address); self.poll_id=self.root.after(16 if not self.events.empty() else 50,self.poll)
        for key in ('Control-a','Control-c','Control-x','Control-v','Control-KeyPress','F2','Delete','F5','BackSpace','Alt-Left','Alt-Right','Control-Shift-n'):
            self.root.bind('<'+key+'>',self.file_shortcut,add='+')
        self.mouse_nav=MouseNavigation(root)
        if self.mouse_nav.error:logger.warning(self.mouse_nav.error)
        self.external_drop=ExternalDrop(root)
        self.external_drop.set_active(self.active())
        for session in self.sessions:self.external_drop.register_pane(session)
        if self.external_drop.error:logger.warning(self.external_drop.error)
        root.bind('<ButtonPress>',self.mouse_button,add='+')
        for s in self.sessions:
            if s.profile.get('auto'):self.root.after(150,lambda s=s:s.toggle())
    def on_tab_changed(self,event=None):
        self.persist();self.refresh_tabs();s=self.active()
        if s:s.render_stats()
    def focus_address(self,event=None):
        s=self.active()
        if not s or self.root.grab_current():return
        pane=s.active_pane or (s.remote if s.connected else s.local)
        pane.address_entry.focus_set();pane.address_entry.selection_range(0,'end');return 'break'
    def mouse_button(self,event):
        if event.num in (8,9):
            self.mouse_travel(-1 if event.num==8 else 1,event.x_root,event.y_root);return 'break'
    def mouse_travel(self,delta,x,y):
        s=self.active()
        if not s or self.root.grab_current():return
        try:w=self.root.winfo_containing(x,y)
        except tk.TclError:return
        if not w or w.winfo_toplevel()!=self.root:return
        pane=None
        while w is not None:
            if w in (s.local,s.remote):pane=w;break
            w=getattr(w,'master',None)
        pane=pane or s.active_pane or s.local
        if pane.remote and (s.busy or not s.connected):return
        s.active_pane=pane;pane.travel(delta)
    def file_shortcut(self,event):
        w=self.root.focus_get();s=self.active()
        if not s or not w or w.winfo_toplevel()!=self.root or isinstance(w,(tk.Entry,ttk.Entry,ttk.Combobox,tk.Text,ttk.Treeview)):return
        pane=s.active_pane or (s.remote if s.connected else s.local)
        if event.state & 4 and event.keysym.lower()!='n':return pane.control_key(event)
        fn={'F2':lambda:s.rename(pane.remote),'Delete':lambda:s.delete(pane.remote),'F5':lambda:pane.go(pane.current,False),'BackSpace':pane.up,'Left':lambda:pane.travel(-1),'Right':lambda:pane.travel(1),'n':lambda:s.mkdir(pane.remote),'N':lambda:s.mkdir(pane.remote)}.get(event.keysym)
        if fn:return pane.shortcut(fn)
    def discover(self):
        d=tk.Toplevel(self.root);d.title('Discover local servers');d.geometry('640x380');d.configure(bg=BG);d.transient(self.root);f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        row=ttk.Frame(f);row.pack(fill='x');net=tk.StringVar(value=suggested_network());ports=tk.StringVar(value='21,22,2121,5000');ttk.Label(row,text='IPv4 subnet').pack(side='left');ttk.Entry(row,textvariable=net,width=20).pack(side='left',padx=5);ttk.Label(row,text='Ports').pack(side='left');ttk.Entry(row,textvariable=ports,width=22).pack(side='left',padx=5)
        t=ttk.Treeview(f,columns=('host','port','protocol','banner'),show='headings');t.pack(fill='both',expand=True,pady=8)
        for col,w in [('host',115),('port',60),('protocol',75),('banner',330)]:t.heading(col,text=col.title());t.column(col,width=w)
        events=queue.Queue();stop=threading.Event();status=tk.StringVar(value='Scan only devices on your own local network.');ttk.Label(f,textvariable=status).pack(anchor='w')
        def start():
            if startbtn.instate(['disabled']):return
            network=net.get(); portlist=ports.get().split(',');stop.clear();t.delete(*t.get_children());startbtn.state(['disabled']);status.set('Scanning…')
            def work():
                try:scan(network,portlist,stop,lambda *a:events.put(('found',a)));events.put(('done',None))
                except Exception as e:events.put(('error',str(e)))
            threading.Thread(target=work,daemon=True).start()
        def poll():
            while True:
                try:kind,data=events.get_nowait()
                except queue.Empty:break
                if kind=='found':t.insert('','end',values=data)
                else:startbtn.state(['!disabled']);status.set(data if kind=='error' else f'{len(t.get_children())} server(s) found'+(' · stopped' if stop.is_set() else ''))
            d.after(100,poll)
        def use(event=None):
            if not t.selection():return
            host,port,protocol,_=t.item(t.selection()[0],'values');p=default_profile(host);p.update(host=host,port=int(port),protocol=protocol,username='' if protocol=='SFTP' else 'anonymous');r=self.dialog(p,'')
            if r:s=self.add(*r);s.toggle();close()
        def close():stop.set();d.destroy()
        buttons=ttk.Frame(f);buttons.pack(fill='x',pady=5);startbtn=ttk.Button(buttons,text='Scan',command=start);startbtn.pack(side='left');ttk.Button(buttons,text='Stop',command=stop.set).pack(side='left',padx=4);ttk.Button(buttons,text='Create connection',command=use).pack(side='right');t.bind('<Double-1>',use);d.protocol('WM_DELETE_WINDOW',close);poll()
    def get_password(self,p):
        if p.get('remember'):
            try:
                import keyring; return keyring.get_password(KEYRING_SERVICE,p['id']) or ''
            except Exception:return ''
        return ''
    def show_empty(self):
        if str(self.empty) not in self.notebook.tabs():self.notebook.add(self.empty,text='Start')
    def add(self,p,password,select=True):
        p={**default_profile(),**p}
        if str(self.empty) in self.notebook.tabs():self.notebook.forget(self.empty)
        s=Session(self,p,password); self.sessions.append(s); self.notebook.add(s,text='○ '+p['name']);
        if p.get('pinned'):
            self.sessions.sort(key=lambda x:not x.profile.get('pinned',False))
            for i,tab in enumerate(self.sessions):self.notebook.insert(i,tab)
        if select:self.notebook.select(s)
        if hasattr(self,'external_drop'):self.external_drop.register_pane(s)
        self.refresh_tabs();self.persist();return s
    def dialog(self,p,password):
        d=ProfileDialog(self,p,password); self.root.wait_window(d); return d.result
    def new(self):
        r=self.dialog(default_profile(),'')
        if r:
            s=self.add(*r); s.toggle()
    def edit(self,s):
        if s.busy or s.pending or s.failed:
            messagebox.showinfo('Transfer queue','Finish or remove all queued and failed jobs before changing the connection.',parent=self.root);return
        r=self.dialog(s.profile,s.password)
        if not r:return
        s.cancel_retry();s.want_connection=False;s.retry_count=0
        if s.adapter:s.adapter.close();s.adapter=None
        s.set_connection_state(False);s.remote_clipboard=None;s.clipboard=None;s.profile,s.password=r;s.update_url();s.remote.show('',[],False);s.remote.history=[];s.remote.index=-1;s.remote.path.set(s.profile['remote'] or '/');s.local.go(s.profile['local'] or str(Path.home()));self.refresh_tabs();self.persist();s.toggle()
    def select_tab(self,s):
        self.notebook.select(s);(s.active_pane or s.remote if s.connected else s.active_pane or s.local).focus_list()
    def active(self):
        target=self.notebook.select();return next((s for s in self.sessions if str(s)==target),None)
    def close_active(self):
        s=self.active()
        if s:self.close(s)
    def close(self,s):
        if s.profile.get('pinned') and not messagebox.askyesno('Pinned tab','Close this pinned connection?',parent=self.root):return
        if s.busy or s.pending or s.failed:
            messagebox.showinfo('Busy','Finish or remove all waiting and failed jobs before closing this tab.',parent=self.root);return
        if s.adapter:s.adapter.close();s.adapter=None
        s.cancel_retry();s.closed=True;self.closed_profiles.insert(0,s.profile.copy());self.closed_profiles=self.closed_profiles[:30];self.sessions.remove(s);self.notebook.forget(s);s.destroy()
        if not self.sessions:self.show_empty()
        self.persist();self.refresh_tabs()
    def restore(self):
        if not self.closed_profiles:
            messagebox.showinfo('Restore tab','No closed tabs yet.',parent=self.root);return
        p=self.closed_profiles.pop(0);s=self.add(p,self.get_password(p));s.toggle()
    def tab_at(self,event):
        try:i=self.notebook.index('@%s,%s'%(event.x,event.y)); tab=self.notebook.tabs()[i];return next((s for s in self.sessions if str(s)==tab),None)
        except tk.TclError:return None
    def middle_close(self,event):
        s=self.tab_at(event)
        if s:self.close(s)
    def tab_menu(self,event):
        s=self.tab_at(event)
        if not s:return
        self.menu_for(s,event)
    def menu_for(self,s,event):
        m=tk.Menu(self.root,tearoff=0,bg=FIELD,fg=FG,activebackground='#354b70',activeforeground=FG);m.add_command(label='Connection settings',command=lambda:self.edit(s));m.add_command(label='Unpin tab' if s.profile.get('pinned') else 'Pin tab',command=lambda:self.pin(s));m.add_command(label='Close tab',command=lambda:self.close(s));m.add_command(label='Move left',command=lambda:self.move(s,-1));m.add_command(label='Move right',command=lambda:self.move(s,1));m.tk_popup(event.x_root,event.y_root)
    def pin(self,s):
        s.profile['pinned']=not s.profile.get('pinned',False);self.sessions.sort(key=lambda x:not x.profile.get('pinned',False))
        for i,tab in enumerate(self.sessions):self.notebook.insert(i,tab)
        self.refresh_tabs();self.persist()
    def move(self,s,delta):
        i=self.sessions.index(s);j=i+delta
        if 0<=j<len(self.sessions) and bool(s.profile.get('pinned'))==bool(self.sessions[j].profile.get('pinned')):self.sessions.insert(j,self.sessions.pop(i));self.notebook.insert(j,s);self.persist();self.refresh_tabs()
    def persist(self):
        if self.loading:return
        try:
            data=dict(profiles=[s.profile for s in self.sessions],closed=self.closed_profiles,active=self.sessions.index(self.active()) if self.active() else 0,ui_scale=UI_SCALE,fast_ui=True,v08_health_defaults=True)
            sig=json.dumps(data,ensure_ascii=False,sort_keys=True)
            if getattr(self,'_saved_signature',None)!=sig:save(data);self._saved_signature=sig
        except OSError as e:self.root.title(APP_NAME+' — settings not saved: '+str(e))
    def refresh_tabs(self):
        if hasattr(self,'external_drop'):self.external_drop.set_active(self.active())
        for s in self.sessions:
            text=('◆ ' if s.profile.get('pinned') else '')+('◉ ' if s.busy else '● ' if s.connected else '○ ')+s.profile['name'];image=self.icons.get(s.profile.get('device'),self.icons['Other']);sig=(text,str(image))
            if getattr(s,'_tab_sig',None)!=sig:
                self.notebook.tab(s,text=text,image=image,compound='left');s._tab_sig=sig
        self.tabs.render()
    def handle_external_drop(self,session,folder,x,y,paths,destination=None):
        if session.closed or session not in self.sessions or self.active() is not session:return
        if self.root.grab_current():return
        pane=session.remote
        px,py=pane.winfo_rootx(),pane.winfo_rooty()
        if not (px<=x<px+pane.winfo_width() and py<=y<py+pane.winfo_height()):return
        if not session.connected or session.disconnect_requested or not folder or pane.current!=folder:
            messagebox.showinfo('Upload files','Connect to the device and open the destination folder before dropping files.',parent=self.root);return
        # While a remote navigation request is in progress, don't guess the destination.
        if session.operation=='Reading remote folder…':
            messagebox.showinfo('Upload files','Wait for the folder to open, then drop the files again.',parent=self.root);return
        tree=pane.tree;tx,ty=tree.winfo_rootx(),tree.winfo_rooty()
        if destination is None:destination=pane.drop_destination(x,y)
        pane.focus_list();session.active_pane=pane
        session.external_upload(paths,destination)
    def poll(self):
        try:self.poll_events()
        except Exception:logger.exception('UI event processing failed')
        finally:
            if not getattr(self,'shutting_down',False):self.poll_id=self.root.after(16 if not self.events.empty() else 50,self.poll)
    def poll_events(self):
        if hasattr(self,'external_drop'):
            while self.external_drop.events:
                self.handle_external_drop(*self.external_drop.events.popleft())
            if self.external_drop.error:
                logger.warning(self.external_drop.error);self.external_drop.error=None
        if hasattr(self,'mouse_nav'):
            while self.mouse_nav.events:self.mouse_travel(*self.mouse_nav.events.popleft())
        deadline=time.monotonic()+.008;tabs_dirty=False
        for i in range(300):
            if i and time.monotonic()>=deadline:break
            try:s,event,args=self.events.get_nowait()
            except queue.Empty:break
            if s.closed:continue
            if event in ('connected','connectionstate','done','error'):tabs_dirty=True
            if event in ('batchplan','scanissues','filestart','fileprogress','filecomplete','filefailed','transferresult','transferdone','done','error'):s._stats_dirty=True
            if event=='connected':
                if not s.disconnect_requested:s.set_connection_state(True)
            elif event=='connectionstate':s.set_connection_state(args[0] and not s.disconnect_requested)
            elif event=='notice':
                s.detail.set(args[0])
                if args[0].startswith('Connection lost'):s.status.set(args[0])
            elif event=='listing':
                p,entries,history=args;s.remote.show(p,entries,history);s.profile['remote']=p;self.persist()
            elif event=='moved':
                if args[1]:s.remote_clipboard=None
                s.detail.set(f'Moved {args[0]} item(s) on device')
            elif event=='batchplan':s.batch.plan(*args)
            elif event=='scanissues':s.batch.scan_issues(*args)
            elif event=='filestart':
                if s.batch.active:s.batch.begin(*args)
            elif event=='fileprogress':s.batch.progress(*args)
            elif event=='filecomplete':s.batch.complete(*args)
            elif event=='filefailed':s.batch.fail_file(*args)
            elif event=='localrefresh':s.local.go(s.local.current,False)
            elif event=='itemprogress':
                name,completed,processed,total,failed=args;s.progress.set(100 if processed==total and not failed else 0);s.overall.set(100*completed/total);s.detail.set(name);s.overall_text.set(f'{completed} / {total} items moved/copied · {processed} processed');s.metrics['Files'].set(str(total)+' items');s.metrics['Completed'].set(str(completed));s.metrics['Remaining'].set(str(total-completed));s.metrics['Transferred'].set('—');s.metrics['Avg. speed'].set('—');s.metrics['ETA'].set('—');s.queue_label.set(f'{processed}/{total} processed · {failed} failed')
            elif event=='itemresult':
                completed,total,errors,clip,remaining=args;s.last_errors=errors;s.detail.set(f'{completed}/{total} items completed · {len(errors)} issues');s.status.set('Partial operation' if errors else 'Operation completed');s.item_summary=True
                if clip and s.clipboard:
                    remote,source,_,cut=s.clipboard;s.clipboard=(remote,source,remaining,cut) if remaining else None;s.remote_clipboard=(source,remaining) if remote and cut and remaining else None
                if errors:logger.warning('%s', '\n'.join(errors));s.show_errors(errors)
            elif event=='transferresult':
                errors=args[0];s.last_errors=errors;s.batch.finish(not errors);s.detail.set('Transfer completed' if not errors else f'Incomplete transfer · {len(errors)} issues')
                if s.current_job and s.current_job['download']:s.local.go(s.local.current,False)
                if errors:
                    s.failed.append(s.current_job);s.current_job=None;logger.warning('%s','\n'.join(errors));s.show_errors(errors)
                else:s.current_job=None;s.progress.set(100)
            elif event=='transferdone':s.batch.finish(True);s.current_job=None;s.progress.set(100);s.detail.set('Transfer completed');s.local.go(s.local.current,False)
            elif event=='trust':
                host,typ,fp,evt,result=args;result.append(messagebox.askyesno('Verify SSH host key',f'{host}\n{typ}\n{fp}\n\nCompare this fingerprint with your server before trusting it. Trust this host key?',parent=self.root));evt.set()
            elif event=='done':
                operation=s.operation;s.busy=False;s.current_job=None;s.last_activity=time.monotonic();s.operation=None
                # Disconnect may have been clicked after the worker posted completion.
                if s.disconnect_requested and s.adapter:s.adapter.close();s.adapter=None
                s.set_connection_state(args[0] and not s.disconnect_requested)
                if s.connected:
                    s.retry_count=0
                    if operation=='Connecting…':s.queue_paused=False
                    s.status.set('Connected'+(' · issues recorded' if s.last_errors else ''))
                elif s.disconnect_requested or not s.want_connection:
                    s.status.set('Disconnected')
                else:
                    s.queue_paused=True;s.status.set('Connection lost');s.schedule_retry()
                s.update_queue();s.next_job()
            elif event=='error':
                operation=s.operation;s.busy=False;s.operation=None;s.last_activity=time.monotonic();s.queue_paused=True;s.last_errors=[args[0]];s.detail.set(args[0]);lost=args[3]
                if s.disconnect_requested:
                    if s.adapter:s.adapter.close();s.adapter=None
                    lost=True
                if lost:s.set_connection_state(False)
                s.status.set('Disconnected · error' if lost else 'Connected · operation failed');s.remote.path.set(s.remote.current or s.profile['remote'] or '/')
                if s.current_job:
                    s.current_job.setdefault('errors',[]).append(args[0]);s.batch.finish(False);s.failed.append(s.current_job);s.current_job=None;s.update_queue()
                if args[2] or s.disconnect_requested:s.want_connection=False;s.status.set('Disconnected' if s.disconnect_requested else 'Operation cancelled')
                elif args[1] and s.schedule_retry():pass
                elif operation=='Checking connection…':logger.warning('Idle health check failed: %s',args[0])
                else:s.show_errors([args[0]])
                if not lost and not args[2]:s.queue_paused=False;s.next_job()
        if tabs_dirty:self.refresh_tabs()
        now=time.monotonic();active=self.active()
        for s in self.sessions:
            if s is active and (s._stats_dirty or s.batch.active) and now-s._last_stats_render>=.25:s.render_stats()
            if s.connected and s.want_connection and s.profile.get('keepalive',True) and not s.busy and time.monotonic()-s.last_activity>45:
                s.run('Checking connection…',lambda s=s:(s.ensure(),s.adapter.ping()))
    def shutdown(self):
        if any(s.busy or s.pending or s.failed for s in self.sessions):
            if not messagebox.askyesno('Exit '+APP_NAME,'Transfers or queued/failed jobs exist. Exit anyway? The queue is not saved, and partial remote uploads may remain.',parent=self.root):return
        self.persist()
        for s in self.sessions:
            s.cancel.set();s.cancel_retry()
            if not s.busy and s.adapter:s.adapter.close()
        self.shutting_down=True;self.root.after_cancel(self.poll_id); self.root.destroy()

def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=='__main__':
    if '--self-test' in sys.argv:
        root=tk.Tk();app=App(root);root.update();root.destroy()
    else:main()
