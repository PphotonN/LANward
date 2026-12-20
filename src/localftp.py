from __future__ import annotations
import os, sys, re, json, time, uuid, threading, queue, posixpath, shutil, subprocess, socket, tkinter as tk, ftplib, logging, tempfile
from tkinter import ttk, messagebox, simpledialog, filedialog
from pathlib import Path
from collections import deque
from resilience import Resilient, transient, connection_lost
from discovery import scan, suggested_network
import i18n, modern_ui
import tkinter.font as tkfont
from i18n import tr as T, UIVar
from transfer_stats import Batch, plan_job, Work
from remote_move import move_items
from modern_ui import device_icon, enable_dpi_awareness, install_dpi, CONTROL, decorate, file_icons, Sidebar, dark_titlebars_everywhere, apply_scale, set_fast_rendering, set_default_font, GLYPH, has_glyphs, ACCENT, CARD, SUCCESS, DANGER, CONTROL_CARD
from mouse_nav import MouseNavigation
from external_drop import ExternalDrop, upload_groups
from backend import FTP, SFTP, Entry, Cancelled, remote_join, remote_parent, local_entries, upload_tree, download_tree, safe_local_child

DEVICE_ICONS={'Computer':'PC','PS1':'P1','PS2':'P2','PS3':'P3','PS4':'P4','PS5':'P5','PS Vita':'VI','PSP':'PS','Xbox':'XB','Xbox 360':'36','Switch':'SW','Wii':'WI','Wii U':'WU','3DS':'3D','DS':'DS','NAS':'HD','Steam Deck':'SD','Linux':'LX','Other':'FT'}
from modern_ui import BG, PANEL, FIELD, LINE, FG, MUTED, FLYOUT
BLUE=ACCENT; GREEN=SUCCESS; RED=DANGER
GLYPH_RIGHT='▸'; GLYPH_DOWN='▾'
APP_NAME='LANward'
APP_VERSION='0.17.0'
AUTHOR=''  # no author line in the interface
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

def short_date(text,today=None):
    """'2026-12-20 17:50' → '17:50' today, '20.12 17:50' this year, '20.12.2025' before."""
    m=__import__('re').match(r'^(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d:\d\d))?',text or '')
    if not m:return text or ''
    y,mo,d,hm=m.groups();today=today or time.strftime('%Y-%m-%d')
    if f'{y}-{mo}-{d}'==today and hm:return hm
    if y==today[:4]:return f'{d}.{mo}'+(f' {hm}' if hm else '')
    return f'{d}.{mo}.{y}'

RELEASES_API='https://api.github.com/repos/PphotonN/LANward/releases/latest'
RELEASES_PAGE='https://github.com/PphotonN/LANward/releases/latest'

def version_tuple(text):
    """'v0.16.1' → (0, 16, 1); unknown text → ()."""
    return tuple(int(x) for x in re.findall(r'\d+',text or '')[:3])

def latest_release(timeout=6):
    """Ask GitHub for the newest published release: (version, page URL), or None.
    Only the app name and version go out (User-Agent); nothing about the user."""
    import urllib.request
    req=urllib.request.Request(RELEASES_API,headers={'Accept':'application/vnd.github+json','User-Agent':f'LANward/{APP_VERSION}'})
    with urllib.request.urlopen(req,timeout=timeout) as r:data=json.loads(r.read().decode('utf-8'))
    if data.get('draft') or data.get('prerelease') or not data.get('tag_name'):return None
    return str(data['tag_name']).lstrip('vV'),data.get('html_url') or RELEASES_PAGE

def set_changed(var,value):
    if var.get()!=value:var.set(value)

def duration(seconds):
    if seconds is None:return '—'
    n=max(1,round(seconds));h,n=divmod(n,3600);m,n=divmod(n,60)
    return f'{h}h {m:02}m' if h else f'{m}m {n:02}s' if m else f'{n}s'

def style(root):
    s=ttk.Style(root); decorate(root,s); return s

# Defaults of popular homebrew FTP servers. They are applied only to fields
# the user has not changed, so a custom port is never overwritten.
PRESET_DEFAULTS=dict(protocol='FTP',port=21,username='anonymous',password='')
DEVICE_PRESETS={
    'Computer':dict(hint='Any FTP server on a PC, e.g. FileZilla Server. Or choose Linux for SSH/SFTP.'),
    'PS1':dict(hint='Use the FTP server of the device that holds your PS1 games.'),
    'PS2':dict(hint='wLaunchELF / uLaunchELF FTP: usually port 21, no password.'),
    'PS3':dict(hint='webMAN MOD or multiMAN: port 21, no password needed.'),
    'PS4':dict(port=2121,hint='GoldHEN FTP: port 2121, no password needed.'),
    'PS5':dict(port=2121,hint='etaHEN / ftpsrv: port 2121 (some payloads use 1337).'),
    'PS Vita':dict(port=1337,hint='VitaShell: press SELECT to start FTP. Port 1337.'),
    'PSP':dict(hint='PSP FTP homebrew: usually port 21, no password.'),
    'Xbox':dict(username='xbox',password='xbox',hint='Original Xbox dashboards (XBMC, UnleashX): user xbox / password xbox.'),
    'Xbox 360':dict(username='xboxftp',password='xboxftp',hint='Aurora / FSD: user xboxftp / password xboxftp.'),
    'Switch':dict(port=5000,hint='sys-ftpd / ftpd: port 5000.'),
    'Wii':dict(hint='ftpii: port 21, no password.'),
    'Wii U':dict(hint='ftpiiu Everywhere: port 21, no password.'),
    '3DS':dict(port=5000,hint='ftpd: port 5000, no password.'),
    'DS':dict(hint='Use the FTP server of the device that holds your DS files.'),
    'NAS':dict(hint='Turn on FTP (or SFTP) in the NAS settings and use your NAS login.'),
    'Steam Deck':dict(protocol='SFTP',port=22,username='deck',hint='Desktop mode: run "passwd" once, then "sudo systemctl start sshd". User deck.'),
    'Linux':dict(protocol='SFTP',port=22,username='',hint='SSH / SFTP with your Linux user name and password.'),
    'Other':dict(hint='Enter the address shown by the FTP app on your device.'),
}
def preset(device):
    return {**PRESET_DEFAULTS,**{k:v for k,v in DEVICE_PRESETS.get(device,{}).items() if k!='hint'}}

def guess_device(banner,protocol=''):
    """Best-effort device name from a server greeting; None when unknown."""
    b=(banner or '').lower()
    for keys,device in ((('webman','multiman','ps3'),'PS3'),(('goldhen','ps4'),'PS4'),(('etahen','ps5'),'PS5'),(('vitashell','vita'),'PS Vita'),
                        (('ftpiiu','wii u','wiiu'),'Wii U'),(('ftpii',' wii'),'Wii'),(('sys-ftpd','switch'),'Switch'),(('3ds',),'3DS'),
                        (('aurora','freestyle','xbox 360','xbox360'),'Xbox 360'),(('xbox','unleashx','xbmc','avalaunch'),'Xbox'),
                        (('synology','diskstation','qnap','truenas','openmediavault'),'NAS'),(('steamdeck','steam deck'),'Steam Deck')):
        if any(k in b for k in keys):return device
    return 'Linux' if protocol=='SFTP' else None

def parse_address(text):
    """Accept '192.168.1.5', '192.168.1.5:2121' or 'ftp://192.168.1.5:2121/path'. Returns (host, port|None, protocol|None)."""
    text=text.strip();protocol=None;port=None
    if '://' in text:
        scheme,text=text.split('://',1);protocol={'ftp':'FTP','ftps':'FTPS','sftp':'SFTP','ssh':'SFTP'}.get(scheme.strip().lower())
        if protocol is None:raise ValueError(f'Unsupported address type: {scheme}://')
    text=text.split('/',1)[0].strip()
    if '@' in text:text=text.rsplit('@',1)[1]
    if text.count(':')==1:
        text,raw=text.split(':');raw=raw.strip()
        if not raw.isdigit():raise ValueError('The port after ":" must be a number.')
        port=int(raw)
    return text.strip(),port,protocol

def friendly_error(text):
    t=str(text);low=t.lower()
    if '10061' in t or 'refused' in low:return 'The device refused the connection: the FTP app is not running or the port is wrong.'
    if 'timed out' in low or '10060' in t:return 'The device did not answer in time.'
    if 'getaddrinfo' in low or '11001' in t:return 'This address could not be found.'
    if t.startswith('530') or 'authentication' in low or 'login' in low:return 'The user name or password was not accepted.'
    if '10065' in t or '10051' in t or 'unreachable' in low:return 'The network or device is unreachable.'
    return t

def center(window,parent,size=None):
    # Lay the window out while it is hidden, then show it once, already in place (no jump or flicker).
    hidden=window.state()!='normal' or not window.winfo_ismapped()
    if hidden:window.withdraw()
    window.update_idletasks()
    w,h=size or (window.winfo_reqwidth(),window.winfo_reqheight())
    try:
        x=parent.winfo_rootx()+(parent.winfo_width()-w)//2;y=parent.winfo_rooty()+(parent.winfo_height()-h)//3
        window.geometry(f'+{max(0,x)}+{max(0,y)}')
    except tk.TclError:pass
    if hidden:window.deiconify()

def ask_choice(parent,title,heading,message,choices,default=0):
    """Small modal with explicit buttons. choices: [(label, value, accent)]. Returns a value, or None if closed."""
    d=tk.Toplevel(parent);d.title(title);d.configure(bg=BG);d.resizable(False,False);d.transient(parent.winfo_toplevel());result=[None]
    f=ttk.Frame(d,padding=(22,18));f.pack(fill='both',expand=True)
    ttk.Label(f,text=heading,style='Section.TLabel',wraplength=440,justify='left').pack(anchor='w')
    if message:ttk.Label(f,text=message,style='Subtitle.TLabel',wraplength=440,justify='left').pack(anchor='w',pady=(6,0))
    row=ttk.Frame(f);row.pack(fill='x',pady=(18,0));buttons=[]
    def pick(value):result[0]=value;d.destroy()
    for label,value,accent in reversed(choices):
        b=ttk.Button(row,text=label,style='Accent.TButton' if accent else 'TButton',command=lambda v=value:pick(v));b.pack(side='right',padx=(6,0));buttons.insert(0,b)
    d.bind('<Escape>',lambda e:d.destroy());d.bind('<Return>',lambda e:pick(choices[default][1]))
    center(d,parent.winfo_toplevel());d.grab_set();buttons[default].focus_set();d.wait_window()
    return result[0]

def ask_overwrite(parent,verb,count,destination):
    """True: replace existing files, False: skip them, None: cancel."""
    where=destination if len(str(destination))<=60 else '…'+str(destination)[-58:]
    return ask_choice(parent,f'{verb} files',f'{verb} {count} item(s) to {where}?','If a file with the same name already exists there:',
                      [('Cancel',None,False),('Replace existing',True,False),('Skip existing',False,True)],default=2)

class ProfileDialog(tk.Toplevel):
    """Simple device setup: device type, address and an optional name.
    Protocol details stay folded under 'Advanced settings'."""
    def __init__(self,app,p,password):
        super().__init__(app.root);self.app=app;self.new=not any(x.profile.get('id')==p.get('id') for x in app.sessions);self.result=None;self.p=p.copy();self.withdraw()  # shown by center() when fully built
        self.title('Add device' if self.new else 'Connection settings');self.configure(bg=BG);self.resizable(False,False);self.transient(app.root)
        footer=ttk.Frame(self,padding=(28,10,28,20));footer.pack(side='bottom',fill='x');footer.columnconfigure(0,weight=1)
        frame=ttk.Frame(self,padding=(28,22,28,8));frame.pack(side='top',fill='both',expand=True);frame.columnconfigure(0,weight=1)
        self.vars={k:tk.StringVar(value=str(p.get(k,''))) for k in ('name','device','protocol','host','port','username','encoding','timeout','local','remote')}
        self.vars['password']=tk.StringVar(value=password)
        for key in ('passive','remember','auto','reconnect','keepalive'):self.vars[key]=tk.BooleanVar(value=bool(p.get(key,False)))
        if self.vars['device'].get() not in DEVICE_ICONS:self.vars['device'].set('Other')
        if self.new and self.vars['name'].get() in ('New connection',p.get('host','')):self.vars['name'].set('')
        self.device=self.vars['device'].get();self.applied={k:str(v) for k,v in preset(self.device).items()}
        self.heading=ttk.Label(frame,text='Add a device' if self.new else 'Connection settings',style='Title.TLabel');self.heading.grid(row=0,column=0,sticky='w')
        self.subtitle=ttk.Label(frame,text='Start the FTP app on your console or PC and keep it on the same Wi-Fi / network as this computer.',style='Subtitle.TLabel',wraplength=600,justify='left');self.subtitle.grid(row=1,column=0,sticky='w',pady=(4,18))
        # The type is more than a picture: it also fills in the usual port, protocol and login.
        device_label=ttk.Frame(frame);device_label.grid(row=2,column=0,sticky='w')
        ttk.Label(device_label,text='Device type',style='Section.TLabel').pack(side='left')
        ttk.Label(device_label,text='Sets the icon and the usual port and login.',style='Muted.TLabel').pack(side='left',padx=(10,0))
        tiles=ttk.Frame(frame);tiles.grid(row=3,column=0,sticky='ew',pady=(8,18));self.tile_images={}
        for i,name in enumerate(DEVICE_ICONS):
            self.tile_images[name]=device_icon(app.root,name,30,CONTROL)
            ttk.Radiobutton(tiles,text=name,image=self.tile_images[name],compound='top',value=name,variable=self.vars['device'],style='PageTile.Toolbutton',command=self.device_changed).grid(row=i//7,column=i%7,padx=2,pady=2,sticky='nsew')
        for c in range(7):tiles.columnconfigure(c,weight=1,uniform='tile')
        connection_label=ttk.Label(frame,text='Connection',style='Section.TLabel');connection_label.grid(row=4,column=0,sticky='w')
        card=ttk.Frame(frame,style='Card.TFrame',padding=(18,14,16,14));card.grid(row=5,column=0,sticky='ew',pady=(8,0));card.columnconfigure(1,weight=1)
        ttk.Label(card,text='IP address',style='CardText.TLabel').grid(row=0,column=0,sticky='w',padx=(0,16))
        addr=ttk.Frame(card,style='Panel.TFrame');addr.grid(row=0,column=1,sticky='ew');addr.columnconfigure(0,weight=1)
        self.host_entry=ttk.Entry(addr,textvariable=self.vars['host'],style='Card.TEntry');self.host_entry.grid(row=0,column=0,sticky='ew')
        ttk.Label(addr,text='Port',style='CardText.TLabel').grid(row=0,column=1,padx=(12,6));ttk.Entry(addr,textvariable=self.vars['port'],width=6,style='Card.TEntry').grid(row=0,column=2)
        ttk.Button(addr,text='Find on network',style='Card.TButton',command=self.find).grid(row=0,column=3,padx=(8,0))
        self.hint=tk.StringVar();self.hint_label=ttk.Label(card,textvariable=self.hint,style='CardDesc.TLabel',wraplength=520,justify='left');self.hint_label.grid(row=1,column=1,sticky='w',pady=(6,12))
        ttk.Label(card,text='Name',style='CardText.TLabel').grid(row=2,column=0,sticky='w',padx=(0,16))
        name=ttk.Entry(card,textvariable=self.vars['name'],style='Card.TEntry');name.grid(row=2,column=1,sticky='ew')
        ttk.Label(card,text='Optional. Shown in the list on the left.',style='CardDesc.TLabel').grid(row=3,column=1,sticky='w',pady=(4,0))
        self.login=ttk.Frame(frame,style='Card.TFrame',padding=(18,14,16,14));self.login.grid(row=6,column=0,sticky='ew',pady=(3,0));self.login.columnconfigure(1,weight=1);self.login.columnconfigure(3,weight=1)
        ttk.Label(self.login,text='User',style='CardText.TLabel').grid(row=0,column=0,sticky='w',padx=(0,16));ttk.Entry(self.login,textvariable=self.vars['username'],style='Card.TEntry').grid(row=0,column=1,sticky='ew')
        ttk.Label(self.login,text='Password',style='CardText.TLabel').grid(row=0,column=2,sticky='w',padx=(16,10));ttk.Entry(self.login,textvariable=self.vars['password'],show='•',style='Card.TEntry').grid(row=0,column=3,sticky='ew')
        self.toggle_btn=ttk.Button(frame,text='Advanced settings  '+GLYPH_RIGHT,style='Link.TButton',command=self.toggle_advanced);self.toggle_btn.grid(row=7,column=0,sticky='w',pady=(12,0))
        self.main_page=(device_label,tiles,connection_label,card)
        adv=self.advanced=ttk.Frame(frame,padding=(0,0,0,0));adv.columnconfigure(0,weight=1);self.advanced_open=False
        fields=ttk.Frame(adv,style='Card.TFrame',padding=(18,12,16,12));fields.grid(row=0,column=0,sticky='ew');fields.columnconfigure(1,weight=1);r=0
        def row(label,widget,extra=None):
            nonlocal r
            ttk.Label(fields,text=label,style='CardText.TLabel').grid(row=r,column=0,sticky='w',padx=(0,16),pady=3);widget.grid(row=r,column=1,sticky='ew',pady=3)
            if extra:extra.grid(row=r,column=2,padx=(6,0))
            r+=1
        proto=ttk.Combobox(fields,textvariable=self.vars['protocol'],values=['FTP','FTPS','SFTP'],state='readonly',style='Card.TCombobox');proto.bind('<<ComboboxSelected>>',self.proto);row('Protocol',proto)
        row('Folder on this PC',ttk.Entry(fields,textvariable=self.vars['local'],style='Card.TEntry'),ttk.Button(fields,text='Browse',style='Card.TButton',command=self.browse_local))
        row('Start folder on device',ttk.Entry(fields,textvariable=self.vars['remote'],style='Card.TEntry'))
        row('Text encoding (FTP)',ttk.Combobox(fields,textvariable=self.vars['encoding'],values=['utf-8','latin-1','cp1251','cp437'],style='Card.TCombobox'))
        row('Timeout, seconds',ttk.Entry(fields,textvariable=self.vars['timeout'],width=8,style='Card.TEntry'))
        for i,(key,label,desc) in enumerate([('passive','Passive FTP mode','Recommended. Turn off only if listing folders hangs.'),('remember','Remember password','Stored in the Windows credential manager.'),
                                             ('auto','Connect on start','Connect to this device when LANward opens.'),('reconnect','Reconnect automatically','Try again after the network drops.'),
                                             ('keepalive','Keep the connection alive','Send a small check every 45 seconds.')],1):
            c=ttk.Frame(adv,style='Card.TFrame',padding=(18,8,14,8));c.grid(row=i,column=0,sticky='ew',pady=(3,0));c.columnconfigure(0,weight=1)
            ttk.Label(c,text=label,style='CardText.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(c,text=desc,style='CardDesc.TLabel').grid(row=1,column=0,sticky='w')
            ttk.Checkbutton(c,variable=self.vars[key],style='Card.TCheckbutton').grid(row=0,column=1,rowspan=2,sticky='e')
        self.error=UIVar();ttk.Label(footer,textvariable=self.error,style='Error.TLabel',wraplength=560,justify='left').grid(row=0,column=0,sticky='w')
        buttons=ttk.Frame(footer);buttons.grid(row=1,column=0,sticky='ew',pady=(8,0));buttons.columnconfigure((0,1),weight=1,uniform='b')
        ttk.Button(buttons,text='Save and connect' if self.new else 'Save',style='Accent.TButton',command=self.submit).grid(row=0,column=0,sticky='ew',padx=(0,4));ttk.Button(buttons,text='Cancel',command=self.destroy).grid(row=0,column=1,sticky='ew',padx=(4,0))
        for var in (self.vars['username'],self.vars['password']):var.trace_add('write',lambda *a:self.update_login())
        self.bind('<Escape>',lambda e:self.destroy());self.bind('<Return>',lambda e:self.submit());self.protocol('WM_DELETE_WINDOW',self.destroy)
        self.reserve_hint_space();self.update_hint();self.update_login()
        self.lock_size();center(self,app.root,self.fixed_size);self.grab_set();self.host_entry.focus_set()
    def needs_login(self):
        return self.vars['protocol'].get()=='SFTP' or self.vars['username'].get() not in ('anonymous','') or bool(self.vars['password'].get())
    def update_login(self):
        if self.needs_login() or self.advanced_open:self.login.grid()
        else:self.login.grid_remove()
    def toggle_advanced(self):
        self.advanced_open=not self.advanced_open
        # A drill-in page, like Windows Settings: the device page steps aside while advanced settings are open.
        if self.advanced_open:
            for w in self.main_page:w.grid_remove()
            self.advanced.grid(row=8,column=0,sticky='ew');self.login.grid_configure(row=3,pady=(0,3));self.toggle_btn.grid_configure(row=2,pady=(0,10));self.toggle_btn.configure(text='‹  Back to device')
            self.heading.configure(text='Advanced settings');self.subtitle.configure(text='Most devices work without changing anything here.')
        else:
            self.advanced.grid_remove()
            for w in self.main_page:w.grid()
            self.login.grid_configure(row=6,pady=(3,0));self.toggle_btn.grid_configure(row=7,pady=(12,0));self.toggle_btn.configure(text='Advanced settings  '+GLYPH_RIGHT)
            self.heading.configure(text='Add a device' if self.new else 'Connection settings');self.subtitle.configure(text='Start the FTP app on your console or PC and keep it on the same Wi-Fi / network as this computer.')
        self.update_login()
    def lock_size(self):
        """One fixed size for the whole dialog: measured, while it is still hidden, for the longest hint,
        with the login fields and on the advanced page; the largest wins. Nothing then resizes the window."""
        sizes=[];hint=self.hint.get()
        def measure():
            self.update_idletasks();sizes.append((self.winfo_reqwidth(),self.winfo_reqheight()))
        for v in DEVICE_PRESETS.values():
            self.hint.set(T(v.get('hint',''))+'  '+T('The IP address looks like 192.168.1.50; most FTP apps show it on screen.'));measure()
        self.login.grid();measure()
        self.toggle_advanced();measure();self.toggle_advanced()
        self.hint.set(hint);self.update_login()
        self.fixed_size=(max(w for w,h in sizes),max(h for w,h in sizes))
        self.tk.call('wm','geometry',self._w,'%dx%d'%self.fixed_size)  # screen pixels, no DPI scaling
    def reserve_hint_space(self):
        """Keep the window the same size whichever device is picked: reserve room for the longest hint.
        Measured with the font only, so the window is not redrawn while it opens."""
        f=tkfont.Font(font=ttk.Style().lookup('CardDesc.TLabel','font') or 'TkDefaultFont')
        wrap=int(str(self.hint_label.cget('wraplength')) or 520);space=f.metrics('linespace');tallest=0
        for device in DEVICE_PRESETS:
            text=T(DEVICE_PRESETS[device].get('hint',''))+'  '+T('The IP address looks like 192.168.1.50; most FTP apps show it on screen.')
            lines=0
            for para in text.split('\n'):
                lines+=1;line=''
                for word in para.split(' '):
                    trial=(line+' '+word) if line else word
                    if line and f.measure(trial)>wrap:lines+=1;line=word
                    else:line=trial
            tallest=max(tallest,lines*space)
        info=self.hint_label.grid_info();pad=info.get('pady',(0,0))
        pad=sum(int(x) for x in (pad if isinstance(pad,(tuple,list)) else str(pad).split()))
        self.hint_label.master.rowconfigure(int(info['row']),minsize=tallest+pad+2)
        self.hint_label.grid_configure(sticky='nw')
    def update_hint(self):
        self.hint.set(T(DEVICE_PRESETS.get(self.vars['device'].get(),{}).get('hint',''))+'  '+T('The IP address looks like 192.168.1.50; most FTP apps show it on screen.'))
    def device_changed(self):
        device=self.vars['device'].get();new=preset(device)
        for key,value in new.items():
            # Replace only values that still equal the previous device defaults.
            if self.vars[key].get()==self.applied.get(key):self.vars[key].set(str(value))
        self.applied={k:str(v) for k,v in new.items()};self.device=device;self.update_hint();self.update_login()
    def proto(self,event=None):
        old=self.vars['port'].get(); prot=self.vars['protocol'].get()
        if old in ('21','22',''): self.vars['port'].set('22' if prot=='SFTP' else '21')
        if prot=='SFTP' and self.vars['username'].get()=='anonymous': self.vars['username'].set('')
        if prot!='SFTP' and self.vars['username'].get()=='':self.vars['username'].set('anonymous')
        self.update_login()
    def browse_local(self):
        path=filedialog.askdirectory(initialdir=self.vars['local'].get() or str(Path.home()),parent=self)
        if path:self.vars['local'].set(path)
    def find(self):
        self.app.discover(parent=self,on_pick=self.picked)
    def picked(self,host,port,protocol,banner=''):
        device=guess_device(banner,protocol)
        if device and device!=self.vars['device'].get():self.vars['device'].set(device);self.device_changed()
        self.vars['host'].set(host);self.vars['port'].set(str(port))
        if protocol!=self.vars['protocol'].get():self.vars['protocol'].set(protocol);self.proto()
        self.update_login();self.error.set('')
    def submit(self):
        try:
            p=self.p.copy(); p.update({k:v.get() for k,v in self.vars.items() if k!='password'})
            host,port,protocol=parse_address(p['host'])
            if not host:raise ValueError('Enter the IP address of your device, for example 192.168.1.50.')
            if any(c.isspace() for c in host):raise ValueError('The IP address cannot contain spaces.')
            p['host']=host
            if protocol:p['protocol']=protocol
            if port is not None:p['port']=port
            try:p['port']=int(str(p['port']).strip())
            except ValueError:raise ValueError('Port must be a number from 1 to 65535.') from None
            if not 1<=p['port']<=65535:raise ValueError('Port must be a number from 1 to 65535.')
            try:p['timeout']=int(str(p['timeout']).strip())
            except ValueError:p['timeout']=0
            if not 1<=p['timeout']<=300:
                if not self.advanced_open:self.toggle_advanced()
                raise ValueError('Timeout must be from 1 to 300 seconds (Advanced settings).')
            p['name']=p['name'].strip() or (p['device'] if p['device'] not in ('Computer','Other') else host)
            if p['protocol']!='SFTP' and not p['username'].strip():p['username']='anonymous'
            import codecs
            try:codecs.lookup(p['encoding'])
            except LookupError:raise ValueError(f'Unknown text encoding: {p["encoding"]}') from None
            password=self.vars['password'].get()
            if p['remember']:
                try:
                    import keyring; keyring.set_password(KEYRING_SERVICE,p['id'],password)
                except Exception as e: raise ValueError('System keyring is unavailable. Turn off "Remember password" in Advanced settings.\n'+str(e))
            elif self.p.get('remember'):
                try:
                    import keyring; keyring.delete_password(KEYRING_SERVICE,p['id'])
                except Exception: pass
            self.result=(p,password); self.destroy()
        except Exception as e:self.error.set(str(e));self.bell()

IDLE_STATUS={T(x) for x in ('Disconnected','Available on the network','Not found on the network')}|{'Disconnected','Available on the network','Not found on the network'}

def reachable(host,port,timeout=1.5):
    """True when something accepts TCP connections on host:port. Nothing is sent and no login happens."""
    try:
        with socket.create_connection((host,int(port)),timeout=timeout):return True
    except (OSError,ValueError):return False

class FilePane(ttk.Frame):
    def __init__(self,parent,session,remote):
        super().__init__(parent,padding=(14,12,10,10),style='Card.TFrame'); self.session=session; self.remote=remote; self.entries={}; self.history=[]; self.index=-1; self.path=tk.StringVar(value=''); self.current=''
        top=ttk.Frame(self,style='Panel.TFrame'); top.pack(fill='x',pady=(0,8)); self.title_icon=ttk.Label(top,style='CardTitle.TLabel');self.title_icon.pack(side='left',padx=(0,10)); self.title_label=ttk.Label(top,padding=(0,3),style='CardTitle.TLabel');self.title_label.pack(side='left',fill='x',expand=True);self.set_title(); self.newfolder_btn=ttk.Button(top,text=GLYPH['newfolder'],style='CardIcon.TButton',command=lambda:session.mkdir(remote));self.newfolder_btn.pack(side='right',before=self.title_label)
        nav=ttk.Frame(self,style='Panel.TFrame'); nav.pack(fill='x',pady=(0,6))
        self.nav_buttons=[]
        for glyph,fn in [('back',lambda:self.travel(-1)),('forward',lambda:self.travel(1)),('up',self.up),('refresh',lambda:self.go(self.current,False))]:
            btn=ttk.Button(nav,text=GLYPH[glyph],style='CardIcon.TButton',command=fn);btn.pack(side='left');self.nav_buttons.append(btn)
        for btn in self.nav_buttons:btn.state(['disabled'])
        addr=ttk.Entry(nav,textvariable=self.path,style='Card.TEntry'); self.address_entry=addr;addr.pack(side='left',fill='x',expand=True,padx=(6,0)); addr.bind('<Return>',lambda e:(self.go(self.path.get()),self.focus_list(),'break')[-1])
        # Show the end of a long path (the folder you are in), unless the user is editing it.
        self.path.trace_add('write',lambda *a:self.after_idle(self.show_path_end));addr.bind('<Configure>',lambda e:self.show_path_end(),add='+');addr.bind('<FocusOut>',lambda e:self.show_path_end(),add='+')
        if not remote: ttk.Button(nav,text=GLYPH['folder'],style='CardIcon.TButton',command=self.browse).pack(side='right',padx=(4,0),before=addr)
        body=ttk.Frame(self,style='Panel.TFrame'); body.pack(fill='both',expand=True,pady=(4,0)); self.tree=ttk.Treeview(body,columns=('size','modified'),show='tree headings',selectmode='extended'); self.tree.heading('#0',text='Name'); self.tree.heading('size',text='Size'); self.tree.heading('modified',text='Modified'); self.tree.column('#0',width=200,minwidth=80,stretch=True); self.tree.column('size',width=90,anchor='e',stretch=False); self.tree.column('modified',width=100,anchor='e',stretch=False); scroll=self.scroll=ttk.Scrollbar(body,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=self.scrolled); scroll.pack(side='right',fill='y'); self.tree.pack(side='left',fill='both',expand=True); self.tree.tag_configure('even',background=CARD); self.tree.tag_configure('odd',background=CARD); self.tree.tag_configure('link',foreground=MUTED)
        for col in ('#0','size','modified'):self.tree.heading(col,command=lambda c=col:self.sort(c))
        self.sort_col='#0';self.sort_reverse=False;self._row_tags={}
        self.tree.bind('<Double-1>',self.open); self.tree.bind('<Button-3>',self.context); self.tree.bind('<ButtonPress-1>',self.drag_start,add='+'); self.tree.bind('<B1-Motion>',self.drag_motion,add='+'); self.tree.bind('<ButtonRelease-1>',self.drag_end,add='+')
        self.tree.bind('<FocusIn>',lambda e:setattr(session,'active_pane',self))
        # Long names are shortened in the middle so the extension stays visible;
        # the full name, size and date appear when the pointer rests on a row.
        self._name_font=tkfont.Font(font=ttk.Style().lookup('Treeview','font') or 'TkDefaultFont');self._widths={};self._name_avail=None;self._names_job=None
        self.tip=modern_ui.Tooltip(self.tree);self._tip_row=None;self._tip_job=None
        self.tree.bind('<Motion>',self.hover,add='+');self.tree.bind('<Leave>',self.unhover,add='+');self.tree.bind('<MouseWheel>',self.unhover,add='+')
        for key,fn in [('Return',self.open),('F2',lambda:session.rename(remote)),('Delete',lambda:session.delete(remote)),('F5',lambda:self.go(self.current,False)),('BackSpace',self.up),('Alt-Left',lambda:self.travel(-1)),('Alt-Right',lambda:self.travel(1)),('Control-Shift-n',lambda:session.mkdir(remote))]:
            self.tree.bind('<'+key+'>',lambda e,fn=fn:self.shortcut(fn))
        self.tree.bind('<KeyPress>',self.control_key,add='+')
        self.tree.bind('<Control-a>',self.control_key);self.tree.bind('<Control-c>',self.control_key);self.tree.bind('<Control-x>',self.control_key);self.tree.bind('<Control-v>',self.control_key)
        self.count=UIVar(value='0 items'); self.count_label=ttk.Label(self,textvariable=self.count,style='CardMuted.TLabel');self.count_label.pack(side='bottom',anchor='w',pady=(6,0),before=body)
        # Narrow panels drop the date, then the size column, instead of cutting them off.
        self._columns=None;self.tree.bind('<Configure>',self.fit_columns,add='+');body.bind('<Configure>',self.fit_placeholder,add='+')
        self._drop_key=None;self._drop_row=None
        self.drop_edges=[tk.Frame(self,bg=BLUE,bd=0,highlightthickness=0,takefocus=0) for _ in range(4)]
        self.tree.tag_configure('drop_target',background='#1d4a60',foreground='#ffffff')
        self.tree.bind('<<TreeviewSelect>>',self.update_selection,add='+')
        self.tree.bind('<Escape>',self.cancel_drag,add='+')
        self.bind('<Unmap>',lambda e:self.clear_drop() if e.widget is self else None,add='+')
        # Friendly overlay for "not connected" and "empty folder" states.
        self.placeholder=ttk.Frame(body,style='Empty.TFrame',padding=24);self._placeholder_sig=None
        self.placeholder_icon=ttk.Label(self.placeholder,style='EmptyIcon.TLabel');self.placeholder_icon.pack(pady=(0,10))
        self.placeholder_title=ttk.Label(self.placeholder,style='EmptyTitle.TLabel',anchor='center',justify='center');self.placeholder_title.pack()
        self.placeholder_text=ttk.Label(self.placeholder,style='EmptyText.TLabel',anchor='center',justify='center',wraplength=360);self.placeholder_text.pack(pady=(6,0))
        self.placeholder_button=ttk.Button(self.placeholder,style='CardAccent.TButton')
        for w in (self.placeholder,self.placeholder_icon,self.placeholder_title,self.placeholder_text):w.bind('<Button-3>',self.context)
    def set_title(self):
        self.title_label.configure(text=(self.session.profile['name'] or 'Device') if self.remote else 'This PC')
        # The device panel shows the device chosen in the connection settings.
        image=device_icon(self,(self.session.profile.get('device') or 'Other') if self.remote else 'Computer',20,CARD)
        if str(self.title_icon.cget('image'))!=str(image):self.title_icon.configure(image=image)
    def scrolled(self,first,last):
        """Show the scrollbar only when there is something to scroll."""
        self.scroll.set(first,last);needed=float(first)>0 or float(last)<1
        if needed and not self.scroll.winfo_manager():self.scroll.pack(side='right',fill='y',before=self.tree)
        elif not needed and self.scroll.winfo_manager():self.scroll.pack_forget()
    def fit_columns(self,event=None):
        # The date only shows when the panel is wide enough to leave the name plenty of room.
        width=self.tree.winfo_width()/modern_ui.DPI
        columns=('size','modified') if width>=360 else ('size',) if width>=260 else ()
        if columns!=self._columns:self._columns=columns;self.tree.configure(displaycolumns=columns)
        if self._names_job:self.after_cancel(self._names_job)
        self._names_job=self.after(60,self.fit_names)
    def show_path_end(self):
        try:
            if self.focus_get() is not self.address_entry:self.address_entry.xview_moveto(1)
        except (tk.TclError,KeyError):pass
    def text_width(self,text):
        w=self._widths.get(text)
        if w is None:
            if len(self._widths)>20000:self._widths.clear()
            w=self._widths[text]=self._name_font.measure(text)
        return w
    def short_name(self,name):
        """'Very long game name (USA).zip' → 'Very long ga…(USA).zip' when it does not fit."""
        avail=self._name_avail
        if not avail or self.text_width(name)<=avail:return name
        stem,ext=os.path.splitext(name)
        if not stem or len(ext)>10:stem,ext=name,''
        tail=stem[-6:]+ext if len(stem)>12 else ext
        head=stem[:len(stem)-len(tail)+len(ext)] if tail!=ext else stem
        lo,hi=0,len(head)
        while lo<hi:
            mid=(lo+hi+1)//2
            if self.text_width(head[:mid].rstrip()+'…'+tail)<=avail:lo=mid
            else:hi=mid-1
        return (head[:lo].rstrip()+'…'+tail) if lo else name[:max(1,len(name)*avail//max(1,self.text_width(name)))]+'…'
    def fit_names(self):
        self._names_job=None
        try:col=int(self.tree.column('#0','width'))
        except tk.TclError:return
        icon=self.session.app.file_icons['file'].width()
        avail=max(40,col-icon-round(34*modern_ui.DPI))
        if avail==self._name_avail:return
        self._name_avail=avail
        for i,e in self.entries.items():
            text=self.short_name(e.name)
            if self.tree.item(i,'text')!=text:self.tree.item(i,text=text)
    def details(self,e):
        lines=[e.name]
        if e.directory:lines.append(T('Folder'))
        elif e.size is not None:lines.append(f'{T("Size")}: {size_text(e.size)}'+(f' ({e.size:,} B)'.replace(',',' ') if e.size>=1024 else ''))
        if e.modified:lines.append(f'{T("Modified")}: {e.modified}')
        return '\n'.join(lines)
    def hover(self,event):
        row=self.tree.identify_row(event.y) if self.tree.identify_region(event.x,event.y) in ('tree','cell') else ''
        if row==self._tip_row:return
        self.unhover();self._tip_row=row
        if row in self.entries and getattr(self,'drag',None) is None:
            self._tip_job=self.after(450,lambda:self.show_tip(row))
    def show_tip(self,row):
        self._tip_job=None
        if row!=self._tip_row or row not in self.entries or not self.tree.winfo_ismapped():return
        x,y=self.tree.winfo_pointerxy();self.tip.show(self.details(self.entries[row]),x,y)
    def unhover(self,event=None):
        if self._tip_job:self.after_cancel(self._tip_job);self._tip_job=None
        self._tip_row=None;self.tip.hide()
    def fit_placeholder(self,event):
        wrap=max(160,int(event.width/modern_ui.DPI)-60)
        if getattr(self,'_wrap',None)!=wrap:self._wrap=wrap;self.placeholder_text.configure(wraplength=wrap)
    def set_placeholder(self,title=None,text='',button=None,command=None,full=False):
        if title is None:
            if self._placeholder_sig is not None:self.placeholder.place_forget();self._placeholder_sig=None
            return
        sig=(title,text,button,command,full)
        if sig==self._placeholder_sig:return
        self._placeholder_sig=sig;self.placeholder_title.configure(text=title);self.placeholder_text.configure(text=text)
        icon={'Not connected':'connect','Device is available':'wifi','Connecting…':'sync','Could not connect':'error','Device is not set up':'settings'}.get(title,'folder');self.placeholder_icon.configure(text=GLYPH[icon])
        if button:self.placeholder_button.configure(text=button,command=command);self.placeholder_button.pack(pady=(14,0))
        else:self.placeholder_button.pack_forget()
        if full:self.placeholder.place(in_=self.tree,x=0,y=0,relwidth=1,relheight=1)
        else:self.placeholder.place(in_=self.tree,relx=.5,rely=.5,anchor='center')
        self.placeholder.lift()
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
        self.unhover()
        if self.tree.identify_region(event.x,event.y)=='separator':return 'break'  # columns size themselves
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
        m=tk.Menu(self,tearoff=0); m.add_command(label='Download to this PC' if self.remote else 'Send to device',command=lambda:self.session.transfer(self.remote)); m.add_separator()
        m.add_command(label='Cut (Ctrl+X)',command=lambda:self.session.clip(self,True));m.add_command(label='Copy (Ctrl+C)',command=lambda:self.session.clip(self,False));m.add_command(label='Paste (Ctrl+V)',command=lambda:self.session.paste(self),state='normal' if self.session.clipboard else 'disabled');m.add_command(label='Select all (Ctrl+A)',command=lambda:self.tree.selection_set(self.tree.get_children()))
        if self.remote:m.add_command(label='Move to folder…',command=self.session.choose_remote_move)
        m.add_separator()
        m.add_command(label='Rename (F2)',command=lambda:self.session.rename(self.remote)); m.add_command(label='Delete (Del)',command=lambda:self.session.delete(self.remote)); m.add_separator(); m.add_command(label='New folder (Ctrl+Shift+N)',command=lambda:self.session.mkdir(self.remote)); m.add_command(label='Refresh (F5)',command=lambda:self.go(self.current,False))
        if not self.remote and os.name=='nt' and self.current:m.add_command(label='Open in Explorer',command=lambda:os.startfile(self.current))
        m.tk_popup(event.x_root,event.y_root)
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
        if self.remote:self.session.update_controls()
        else:self.set_placeholder(None if new else 'This folder is empty')
    def row_options(self,e,tag):
        return dict(text=self.short_name(e.name),image=self.session.app.file_icons['folder' if e.directory else 'file'],values=('' if e.directory else size_text(e.size),short_date(e.modified)),tags=tag)
    def sorted_entries(self,entries):
        # Stable name tie-break, folders always first.
        def key(e):
            return e.name.casefold() if self.sort_col=='#0' else (e.size if e.size is not None else -1) if self.sort_col=='size' else (e.modified or '',e.name.casefold())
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
        for c,name in (('#0','Name'),('size','Size'),('modified','Modified')):
            text=T(name)+('  ▾' if self.sort_reverse else '  ▴') if c==self.sort_col else T(name)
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
        elif len(items)==1 and not items[0].link and not items[0].directory:self.session.transfer(self.remote,items)
        return 'break'

class Session(ttk.Frame):
    def __init__(self,app,p,password=''):
        super().__init__(app.notebook); self.app=app; self.profile=p; self.password=password; self.adapter=None; self.connected=False; self.busy=False; self.cancel=threading.Event(); self.closed=False; self.pending=deque(); self.failed=[]; self.current_job=None; self.retry_after=None; self.retry_count=0; self.want_connection=False; self.disconnect_requested=False; self.last_activity=time.monotonic(); self.queue_paused=False; self.status=UIVar(value='Disconnected'); self.progress=tk.DoubleVar(value=0); self.detail=UIVar(value='No transfers yet'); self.url=UIVar(); self.remote_clipboard=None; self.clipboard=None;self.active_pane=None;self.operation=None;self.last_errors=[]; self.batch=Batch();self.plan_requests=queue.SimpleQueue();self._stats_dirty=False;self._last_stats_render=0.;self.update_url()
        self.connect_error=None;self.reachable=None;self.user_offline=False;self.last_auto_connect=-1e9;self.details_open=False;self.rate=tk.StringVar(value='')
        self.page_title=tk.StringVar();header=ttk.Frame(self,padding=(28,18,24,10)); header.pack(fill='x'); header.columnconfigure(0,weight=1)
        ttk.Label(header,textvariable=self.page_title,style='Title.TLabel').grid(row=0,column=0,sticky='w')
        line=ttk.Frame(header);line.grid(row=1,column=0,sticky='w',pady=(2,0));self.connection_dot=ttk.Label(line,text='●',style='Offline.TLabel');self.connection_dot.pack(side='left',padx=(0,6));ttk.Label(line,textvariable=self.status,style='Status.TLabel').pack(side='left');ttk.Label(line,text='  ·  ',style='Muted.TLabel').pack(side='left');ttk.Label(line,textvariable=self.url,style='Muted.TLabel').pack(side='left');self.protocol_label=ttk.Label(line,style='Muted.TLabel');self.protocol_label.pack(side='left',padx=(8,0))
        buttons=ttk.Frame(header);buttons.grid(row=0,column=1,rowspan=2,sticky='e');ttk.Button(buttons,text='Settings',command=lambda:app.edit(self)).pack(side='left',padx=(0,8));self.connect_btn=ttk.Button(buttons,text='Connect',style='Accent.TButton',width=12,command=self.toggle);self.connect_btn.pack(side='left')
        panes=ttk.Panedwindow(self,orient='horizontal'); self.local=FilePane(panes,self,False); self.remote=FilePane(panes,self,True); panes.add(self.local,weight=1); panes.add(self.remote,weight=1)
        actions=ttk.Frame(self,padding=(24,4,24,6)); ttk.Button(actions,text='Send to device  →',style='Accent.TButton',command=lambda:self.transfer(False)).pack(side='left'); ttk.Button(actions,text='←  Download to PC',command=lambda:self.transfer(True)).pack(side='left',padx=8); hint=ttk.Label(actions,text='or drag files between the panels',style='Muted.TLabel')
        self.cancel_btn=ttk.Button(actions,text='Stop',command=self.stop);self.cancel_btn.pack(side='right');self.queue_btn=ttk.Button(actions,text='Queue',command=self.queue_dialog);self.queue_btn.pack(side='right',padx=8);hint.pack(side='left',padx=8)
        def fit_hint(event):
            # The drag hint is the first thing to go when the window is narrow.
            need=sum(w.winfo_reqwidth() for w in actions.winfo_children())+round(60*modern_ui.DPI);show=event.width>=need
            if show!=bool(hint.winfo_manager()):
                if show:hint.pack(side='left',padx=8)
                else:hint.pack_forget()
        actions.bind('<Configure>',fit_hint)
        # Compact transfer card. The detailed metrics stay one click away.
        footer=ttk.Frame(self,padding=(18,14,14,14),style='Card.TFrame'); self.queue_label=UIVar(value='');self.overall=tk.DoubleVar(value=0);self.overall_text=UIVar(value='');self.metrics={k:UIVar(value='—') for k in ('Files','Completed','Remaining','Transferred','Avg. speed','ETA')}
        footer.columnconfigure(0,weight=1)
        ttk.Label(footer,textvariable=self.detail,style='CardStrong.TLabel').grid(row=0,column=0,sticky='w');ttk.Label(footer,textvariable=self.rate,style='CardText.TLabel').grid(row=0,column=1,sticky='e',padx=(12,0))
        self.details_btn=ttk.Button(footer,text='Details ▸',style='CardLink.TButton',command=self.toggle_details);self.details_btn.grid(row=0,column=2,sticky='e',padx=(10,0))
        ttk.Progressbar(footer,variable=self.overall,maximum=100,style='Overall.Horizontal.TProgressbar').grid(row=1,column=0,columnspan=3,sticky='ew',pady=(10,8))
        ttk.Label(footer,textvariable=self.overall_text,style='CardMuted.TLabel').grid(row=2,column=0,sticky='w');ttk.Label(footer,textvariable=self.queue_label,style='CardMuted.TLabel').grid(row=2,column=1,columnspan=2,sticky='e')
        details=self.details=ttk.Frame(footer,style='Panel.TFrame');details.columnconfigure(tuple(range(6)),weight=1,uniform='metric')
        ttk.Label(details,text='Current file',style='CardMuted.TLabel').grid(row=0,column=0,columnspan=6,sticky='w',pady=(10,2));ttk.Progressbar(details,variable=self.progress,maximum=100,style='File.Horizontal.TProgressbar').grid(row=1,column=0,columnspan=6,sticky='ew',pady=(0,8))
        for i,(key,var) in enumerate(self.metrics.items()):
            cell=ttk.Frame(details,style='Panel.TFrame');cell.grid(row=2,column=i,sticky='nsew',padx=(0,8));ttk.Label(cell,text=key,style='CardMuted.TLabel').pack(anchor='w');ttk.Label(cell,textvariable=var,style='Metric.TLabel').pack(anchor='w',pady=(2,0))
        footer.pack(side='bottom',fill='x',padx=24,pady=(2,20));actions.pack(side='bottom',fill='x');panes.pack(fill='both',expand=True,padx=24,pady=(4,4));self.update_url()
        saved=p['local'];self.local.go(saved if saved and Path(saved).is_dir() else str(Path.home()))
        if saved and not Path(saved).is_dir():p['local']=saved  # e.g. a USB drive that is not plugged in yet: keep it for next time
        self.remote.path.set(p['remote'] or '/');self.update_controls()
    def drop_ready(self,target):
        return bool(self.connected and self.remote.current and target.current and self.operation!='Reading remote folder…' and not self.closed and not self.disconnect_requested)
    def clear_drop_hints(self):
        self.local.clear_drop();self.remote.clear_drop()
    def update_url(self):
        p=self.profile
        if hasattr(self,'page_title'):self.page_title.set(p['name'])
        self.url.set(f"{p['host']}:{p['port']}" if p['host'] else 'not set up')
        if hasattr(self,'protocol_label'):self.protocol_label.configure(text=p['protocol'])
        if hasattr(self,'remote'):self.remote.set_title()
    def toggle_details(self):
        self.details_open=not self.details_open
        if self.details_open:self.details.grid(row=3,column=0,columnspan=3,sticky='ew');self.details_btn.configure(text='Details ▾')
        else:self.details.grid_remove();self.details_btn.configure(text='Details ▸')
    def stop(self):
        """Stop the current operation; waiting jobs stay in the queue (paused)."""
        if self.busy:self.queue_paused=True;self.cancel.set();self.status.set('Stopping…')
    def update_controls(self):
        """Refresh state-dependent controls and the remote panel's overlay."""
        if not hasattr(self,'cancel_btn'):return
        self.cancel_btn.state(['!disabled'] if self.busy and self.operation not in (None,'Checking connection…','Reading remote folder…') else ['disabled'])
        r=self.remote;p=self.profile;device=p.get('device','Other');where=f"{p['host']}:{p['port']}"
        if self.connected:
            if r.current and not r.entries and self.operation!='Reading remote folder…':r.set_placeholder('This folder is empty','Drag files here from the left panel or from Explorer to copy them to the device.')
            else:r.set_placeholder(None)
        elif not p['host']:r.set_placeholder('Device is not set up','Open the settings and enter the IP address of your device.','Open settings',lambda:self.app.edit(self),True)
        elif self.busy and self.operation=='Connecting…' or self.retry_after is not None or self.want_connection and self.busy:
            r.set_placeholder('Connecting…',f'Trying {where}. This can take a few seconds.',full=True)
        elif self.connect_error:
            r.set_placeholder('Could not connect',f'{friendly_error(self.connect_error)}\n\nCheck that the {device if device not in ("Computer","Other") else "device"} is on, its FTP app is running, and the IP address and port are correct.','Try again',self.toggle,True)
        elif self.reachable:
            r.set_placeholder('Device is available',f'{p["name"]} is on the network. Press Connect to open its files.','Connect',self.toggle,True)
        else:
            what='your '+device if device not in ('Computer','Other') else 'the device'
            r.set_placeholder('Not connected',f'Start the FTP app on {what}, then press Connect.','Connect',self.toggle,True)
        if not self.connected and not self.busy and self.status.get() in IDLE_STATUS:
            self.status.set('Available on the network' if self.reachable else 'Not found on the network' if self.reachable is False else 'Disconnected')
    def set_reachable(self,value):
        if value!=self.reachable:self.reachable=value;self.update_controls()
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
        if online:self.connect_error=None
        if not online:self.clear_drop_hints()
        self.update_controls()
    def run(self,label,fn):
        if self.busy:
            self.status.set('Busy · wait for the current operation');return
        self.busy=True;self.operation=label;self.last_activity=time.monotonic();self.cancel.clear();self.status.set(label);self.app.refresh_tabs();self.update_controls()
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
        self.want_connection=True;self.disconnect_requested=False;self.connect_error=None;self.cancel_retry();self.connect_btn.configure(text='Cancel connect')
        def fn():
            start=self.ensure();path=self.remote.current or self.profile['remote'] or start or '/'
            try:self.emit('listing',*self.adapter.list(path),True)
            except ftplib.error_perm:
                if not start or path==start:raise
                self.emit('listing',*self.adapter.list(start),'fallback');self.emit('notice','Saved folder unavailable; opened server root')
        self.run('Connecting…',fn)
    def toggle(self):
        if self.connected or self.want_connection and (self.busy or self.retry_after is not None):
            self.want_connection=False;self.disconnect_requested=True;self.queue_paused=True;self.cancel_retry();self.retry_count=0;self.user_offline=True
            if self.busy:
                self.cancel.set();self.status.set('Disconnecting…');return
            if self.adapter:self.adapter.close();self.adapter=None
            self.set_connection_state(False);self.status.set('Disconnected');self.app.refresh_tabs();self.update_controls();return
        if self.busy:return
        if not self.profile['host']:self.app.edit(self);return
        self.user_offline=False;self.retry_count=0;self.queue_paused=False;self.connect_session()
    AUTO_RETRY=60
    def auto_connect(self):
        """Connect by itself once the device shows up on the network, unless the user
        disconnected it on purpose or an automatic attempt failed less than a minute ago."""
        if self.connected or self.busy or self.closed or self.user_offline or self.retry_after is not None or not self.profile['host']:return False
        if time.monotonic()-self.last_auto_connect<self.AUTO_RETRY:return False
        self.last_auto_connect=time.monotonic();self.retry_count=0;self.queue_paused=False;self.connect_session();return True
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
        self.retry_after=self.after(2000*self.retry_count,go);self.update_controls();return True
    def remote_list(self,path,history=True):
        self.want_connection=True;self.disconnect_requested=False;self.cancel_retry()
        def fn():
            self.ensure(); self.emit('listing',*self.adapter.list(path),history)
        if not self.profile['host']:self.app.edit(self);return
        self.run('Reading remote folder…',fn)
    def transfer(self,download,items=None,destination=None,source=None,ask=True):
        pane=self.remote if download else self.local; items=list(items if items is not None else pane.selected())
        if not self.connected or not self.remote.current:
            if items or not download:messagebox.showinfo('Not connected',f"Connect to {self.profile['name']} first, then send or download files.",parent=self)
            return
        if not items:
            self.status.set('Select files or folders in the '+('right' if download else 'left')+' panel first');return
        if not self.local.current:return
        remote=(source or self.remote.current) if download else (destination or self.remote.current); local=Path((destination or self.local.current) if download else (source or self.local.current))
        ans=False if not ask else ask_overwrite(self,'Download' if download else 'Send',len(items),local if download else remote)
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
        if not self.batch.jobs:
            set_changed(self.rate,'');set_changed(self.queue_label,'');set_changed(self.overall_text,'Select files and press Send, or drag them to the other panel.');return
        x=self.batch.snapshot(); fmt=lambda n:'—' if n is None else str(n)
        set_changed(self.metrics['Files'],fmt(x['total_files']) if not x['counting'] and not x['scan_issues'] else f"{x['known_files']}+")
        set_changed(self.metrics['Completed'],str(x['completed']));set_changed(self.metrics['Remaining'],fmt(x['remaining']));set_changed(self.metrics['Transferred'],f"{size_text(x['done'])} / {size_text(x['total'])}");set_changed(self.metrics['Avg. speed'],size_text(x['speed'])+'/s' if x['speed']>0 else '—');set_changed(self.metrics['ETA'],duration(x['eta']))
        set_changed(self.overall,x['percent'] or 0);set_changed(self.overall_text,f"{size_text(x['done'])} / {size_text(x['total'])}  ·  "+(f"{x['percent']:.1f}%" if x['percent'] is not None else 'Calculating totals…' if x['counting'] else 'Incomplete scan' if x['scan_issues'] else 'Unknown total size'))
        set_changed(self.queue_label,f"{x['completed']} / {fmt(x['total_files'])} files"+(f" · {len(self.pending)} waiting" if self.pending else '')+(f" · {x['failed_files']} failed" if x['failed_files'] else ''))
        set_changed(self.rate,(size_text(x['speed'])+'/s  ·  '+duration(x['eta'])+' left') if self.batch.active and x['speed']>0 else '')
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
            blocked=[];failed_work=[];listing={}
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
                        else:upload_tree(self.adapter,l,r,self.check,self.report,job['overwrite'],listing)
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
                    choice=ask_choice(d,'Retry job','Retry the failed job?','Files that were already copied are not copied again. For the remaining files with existing names:',[('Cancel',None,False),('Replace existing',True,False),('Skip existing',False,True)],default=2)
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
        data=load(); i18n.set_language(os.environ.get('LANWARD_LANG') or data.get('language') or i18n.DEFAULT); self.language=data.get('language') or i18n.DEFAULT
        self.check_updates=tk.BooleanVar(value=data.get('check_updates',True));self.update_info=None;self.update_results=queue.SimpleQueue();self.update_status=UIVar(value='')
        # The built exe carries the icon itself; running from source uses the .ico next to the code.
        ico=Path(__file__).resolve().parent.parent/'assets'/'lanward.ico'
        if not getattr(sys,'frozen',False) and ico.exists():
            try:root.iconbitmap(default=str(ico))
            except tk.TclError:pass
        i18n.install(); install_dpi(root)
        self.root=root;root.report_callback_exception=lambda typ,value,tb:logger.error('Tk callback failed',exc_info=(typ,value,tb)); self.events=queue.Queue(); self.sessions=[]; self.loading=True; root.title(f'{APP_NAME} {APP_VERSION}'); root.geometry('1200x780'); root.minsize(840,500); style(root); set_fast_rendering(root,True);apply_scale(root,UI_SCALE); self.file_icons=file_icons(root);root.iconphoto(True,self.file_icons['brand_large'],self.file_icons['brand']);dark_titlebars_everywhere(root)
        self.place_window(data.get('window'))
        self.author=f'Version {APP_VERSION}';shell=ttk.Frame(root);shell.pack(fill='both',expand=True)
        self.tabs=Sidebar(shell,self);self.tabs.pack(side='left',fill='y');self.menu_btn=self.tabs.more_item
        self.notebook=ttk.Notebook(shell,style='Browser.TNotebook');self.notebook.pack(side='left',fill='both',expand=True);self.notebook.bind('<<NotebookTabChanged>>',self.on_tab_changed)
        self.closed_profiles=data.get('closed',[]); self.empty=self.build_empty()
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
        # While LANward is the active window, quietly check which saved devices are reachable.
        self.probe_results=queue.SimpleQueue();self.probing=False;self.last_probe=0.;self.probe_id=self.root.after(1500,self.probe)
        root.bind('<FocusIn>',lambda e:self.probe_soon() if e.widget is root else None,add='+')
        # Once per launch, a few seconds in: is there a newer release on GitHub? (Can be turned off in Settings.)
        if self.check_updates.get() and not os.environ.get('LANWARD_NO_UPDATE_CHECK'):self.root.after(4000,self.check_for_update)
        for s in self.sessions:
            if s.profile.get('auto'):self.root.after(150,lambda s=s:s.toggle())
    def build_empty(self):
        e=ttk.Frame(self.notebook,padding=(28,18,28,24));box=ttk.Frame(e);box.pack(fill='x',anchor='n')
        ttk.Label(box,text='Welcome to LANward',style='Title.TLabel').pack(anchor='w')
        ttk.Label(box,text='Copy files to your console or PC over Wi-Fi. No cables and no FTP knowledge needed.',style='Subtitle.TLabel').pack(anchor='w',pady=(4,20))
        for n,(title,text) in enumerate((('Start the FTP app on the device','webMAN on PS3, GoldHEN FTP on PS4, VitaShell on PS Vita, ftpd on Switch / 3DS…'),
                                         ('Use the same network','The device and this computer must be on the same Wi-Fi or router.'),
                                         ('Add the device','Then drag files from This PC into the device panel.')),1):
            card=ttk.Frame(box,style='Card.TFrame',padding=(18,12,18,12));card.pack(fill='x',pady=(0,3))
            ttk.Label(card,text=str(n),style='Step.TLabel',width=2).pack(side='left',padx=(0,12))
            t=ttk.Frame(card,style='Panel.TFrame');t.pack(side='left',fill='x',expand=True);ttk.Label(t,text=title,style='CardText.TLabel').pack(anchor='w');ttk.Label(t,text=text,style='CardDesc.TLabel').pack(anchor='w')
        buttons=ttk.Frame(box);buttons.pack(anchor='w',pady=(20,0))
        ttk.Button(buttons,text='Add device',style='Accent.TButton',command=self.new).pack(side='left');ttk.Button(buttons,text='Find devices automatically',command=self.discover).pack(side='left',padx=8)
        return e
    def app_menu(self):
        m=tk.Menu(self.root,tearoff=0)
        m.add_command(label='Add device…  (Ctrl+T)',command=self.new);m.add_command(label='Find devices on the network…',command=self.discover)
        m.add_command(label='Restore closed tab  (Ctrl+Shift+T)',command=self.restore,state='normal' if self.closed_profiles else 'disabled');m.add_separator()
        m.add_command(label='Keyboard shortcuts',command=self.shortcuts_help)
        if os.name=='nt':m.add_command(label='Open log folder',command=lambda:os.startfile(str(CONFIG)))
        m.add_command(label=f'About {APP_NAME}',command=lambda:messagebox.showinfo(f'About {APP_NAME}',f'{APP_NAME} {APP_VERSION}\n\nCopy files between this computer and consoles, PCs or NAS on your local network (FTP, FTPS, SFTP).\n\nSettings: {CONFIG}',parent=self.root))
        b=self.menu_btn;m.update_idletasks();m.tk_popup(b.winfo_rootx()+b.winfo_width()-8,b.winfo_rooty()+b.winfo_height()-m.winfo_reqheight())
    def shortcuts_help(self):
        messagebox.showinfo('Keyboard shortcuts','\n'.join(('Enter / double-click — open folder, or send / download a file','Ctrl+C, Ctrl+X, Ctrl+V — copy, cut, paste','Ctrl+A — select all','F2 — rename','Delete — delete','F5 — refresh','Backspace — parent folder','Alt+Left / Alt+Right, mouse side buttons — back / forward','Ctrl+Shift+N — new folder','Ctrl+L — edit the address','Ctrl+T — add device','Ctrl+W — close tab','Ctrl+Shift+T — restore closed tab')),parent=self.root)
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
    def discover(self,parent=None,on_pick=None):
        """Scan the local network for FTP/SFTP greetings. With on_pick, return the
        chosen server to a settings dialog instead of creating a connection."""
        owner=parent or self.root
        d=tk.Toplevel(owner);d.title('Find devices on your network');d.geometry('760x500');d.configure(bg=BG);d.transient(owner);f=ttk.Frame(d,padding=(28,22,28,22));f.pack(fill='both',expand=True)
        ttk.Label(f,text='Find devices',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Start the FTP app on your console first. Only your own local network is scanned and nothing is logged into.',style='Subtitle.TLabel',wraplength=660,justify='left').pack(anchor='w',pady=(4,8))
        net=tk.StringVar(value=suggested_network());ports=tk.StringVar(value='21,22,1337,2121,5000')
        settings=ttk.Frame(f);ttk.Label(settings,text='Network').pack(side='left');ttk.Entry(settings,textvariable=net,width=20).pack(side='left',padx=5);ttk.Label(settings,text='Ports').pack(side='left',padx=(8,0));ttk.Entry(settings,textvariable=ports,width=24).pack(side='left',padx=5)
        def toggle_settings():
            if settings.winfo_ismapped():settings.pack_forget();more.configure(text='Scan settings  '+GLYPH_RIGHT)
            else:settings.pack(fill='x',before=box,pady=(0,6));more.configure(text='Scan settings  '+GLYPH_DOWN)
        more=ttk.Button(f,text='Scan settings  '+GLYPH_RIGHT,style='Link.TButton',command=toggle_settings);more.pack(anchor='w')
        box=ttk.Frame(f,style='Card.TFrame',padding=(10,8,10,8));box.pack(fill='both',expand=True,pady=8)
        t=ttk.Treeview(box,columns=('device','host','port','protocol','banner'),show='headings',selectmode='browse');t.pack(fill='both',expand=True)
        for col,w,title in [('device',95,'Device'),('host',120,'IP address'),('port',60,'Port'),('protocol',75,'Type'),('banner',330,'Server says')]:t.heading(col,text=title);t.column(col,width=w,stretch=col=='banner')
        events=queue.Queue();stop=threading.Event();status=UIVar(value='');ttk.Label(f,textvariable=status,style='Status.TLabel').pack(anchor='w')
        def start():
            if startbtn.instate(['disabled']):return
            network=net.get(); portlist=ports.get().split(',');stop.clear();t.delete(*t.get_children());startbtn.state(['disabled']);status.set('Searching… this takes a few seconds.')
            def work():
                try:scan(network,portlist,stop,lambda *a:events.put(('found',a)));events.put(('done',None))
                except Exception as e:events.put(('error',str(e)))
            threading.Thread(target=work,daemon=True).start()
        def poll():
            if not d.winfo_exists():return
            while True:
                try:kind,data=events.get_nowait()
                except queue.Empty:break
                if kind=='found':
                    host,port,protocol,banner=data;t.insert('','end',values=(guess_device(banner,protocol) or '—',host,port,protocol,banner))
                    if len(t.get_children())==1:t.selection_set(t.get_children()[0])
                else:
                    startbtn.state(['!disabled']);n=len(t.get_children())
                    status.set(data if kind=='error' else (f'{n} device(s) found. Select one and press Use.' if n else 'Nothing found. Is the FTP app running on the device? Is it on the same network?')+(' · stopped' if stop.is_set() else ''))
            d.after(100,poll)
        def use(event=None):
            if not t.selection():return
            device,host,port,protocol,banner=t.item(t.selection()[0],'values');port=int(port)
            if on_pick:close();on_pick(host,port,protocol,banner);return
            p=default_profile(host);p.update(host=host,port=port,protocol=protocol,username='' if protocol=='SFTP' else 'anonymous')
            if device in DEVICE_ICONS:p.update(device=device,name=device)
            close();r=self.dialog(p,'')
            if r:s=self.add(*r);s.toggle()
        def close():
            stop.set()
            try:d.grab_release()
            except tk.TclError:pass
            d.destroy()
            if parent is not None and parent.winfo_exists():parent.grab_set()
        buttons=ttk.Frame(f);buttons.pack(fill='x',pady=(8,0));startbtn=ttk.Button(buttons,text='Search again',command=start);startbtn.pack(side='left');ttk.Button(buttons,text='Stop',command=stop.set).pack(side='left',padx=4)
        ttk.Button(buttons,text='Use this device',style='Accent.TButton',command=use).pack(side='right');ttk.Button(buttons,text='Cancel',command=close).pack(side='right',padx=6)
        t.bind('<Double-1>',use);d.bind('<Escape>',lambda e:close());d.protocol('WM_DELETE_WINDOW',close)
        center(d,owner)
        if parent is not None:d.grab_set()
        poll();start()
    def get_password(self,p):
        if p.get('remember'):
            try:
                import keyring; return keyring.get_password(KEYRING_SERVICE,p['id']) or ''
            except Exception:return ''
        return ''
    def settings_open(self):
        page=getattr(self,'settings_page',None);return page is not None and self.notebook.select()==str(page)
    def show_settings(self):
        if getattr(self,'settings_page',None) is None:
            self.settings_page=self.build_settings();self.notebook.add(self.settings_page,text='Settings')
        self.notebook.select(self.settings_page);self.refresh_tabs()
    def build_settings(self):
        e=ttk.Frame(self.notebook,padding=(28,18,28,24));box=ttk.Frame(e);box.pack(fill='x',anchor='n')
        ttk.Label(box,text='Settings',style='Title.TLabel').pack(anchor='w',pady=(0,20))
        def card(title,desc,make,glyph):
            c=ttk.Frame(box,style='Card.TFrame',padding=(16,12,16,12));c.pack(fill='x',pady=(0,3));c.columnconfigure(1,weight=1)
            ttk.Label(c,text=GLYPH[glyph],style='CardIcon.TLabel').grid(row=0,column=0,rowspan=2,padx=(0,16))
            ttk.Label(c,text=title,style='CardText.TLabel').grid(row=0,column=1,sticky='sw');ttk.Label(c,text=desc,style='CardDesc.TLabel').grid(row=1,column=1,sticky='nw')
            make(c).grid(row=0,column=2,rowspan=2,sticky='e')
        names=list(i18n.LANGUAGES.values());codes=list(i18n.LANGUAGES)
        self.language_var=tk.StringVar(value=i18n.LANGUAGES.get(self.language,names[0]))
        def language(c):
            box=ttk.Combobox(c,textvariable=self.language_var,values=names,state='readonly',width=14,style='Card.TCombobox');box.bind('<<ComboboxSelected>>',lambda ev:self.change_language(codes[names.index(self.language_var.get())]));return box
        card('Interface language','Takes effect after LANward restarts.',language,'language')
        card('Keyboard shortcuts','Shortcuts for files and devices.',lambda c:ttk.Button(c,text='Show',style='Card.TButton',command=self.shortcuts_help),'keyboard')
        card('Restore closed device','Bring back the last device you closed.',lambda c:ttk.Button(c,text='Restore',style='Card.TButton',command=self.restore),'restore')
        if os.name=='nt':card('Logs and settings',str(CONFIG),lambda c:ttk.Button(c,text='Open',style='Card.TButton',command=lambda:os.startfile(str(CONFIG))),'folder')
        def updates(c):
            f=ttk.Frame(c,style='Panel.TFrame')
            ttk.Label(f,textvariable=self.update_status,style='CardDesc.TLabel').pack(side='left',padx=(0,12))
            self.update_button=ttk.Button(f,style='Card.TButton');self.update_button.pack(side='left',padx=(0,16));self.refresh_update_controls()
            ttk.Checkbutton(f,variable=self.check_updates,style='Card.TCheckbutton',command=self.persist).pack(side='left')
            return f
        card('Check for updates','When LANward starts, it asks GitHub whether a newer version is out.',updates,'sync')
        card(f'About {APP_NAME}','Copy files between this computer and devices on the local network.',lambda c:ttk.Label(c,text=f'Version {APP_VERSION}',style='CardStrong.TLabel'),'info')
        return e
    def change_language(self,code):
        if code==self.language:return
        self.language=code;self.persist()
        if ask_choice(self.root,'Language changed','Restart LANward to switch the language.','',[('Later',False,False),('Restart now',True,True)],default=1):self.restart()
    def restart(self):
        if any(s.busy or s.pending or s.failed for s in self.sessions):self.shutdown();return
        env={k:v for k,v in os.environ.items() if not k.startswith(('_MEI','_PYI'))};env['PYINSTALLER_RESET_ENVIRONMENT']='1'
        args=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,os.path.abspath(__file__)]
        self.shutdown()
        if getattr(self,'shutting_down',False):subprocess.Popen(args,env=env,close_fds=True)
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
        m=tk.Menu(self.root,tearoff=0);m.add_command(label='Connection settings',command=lambda:self.edit(s));m.add_command(label='Unpin' if s.profile.get('pinned') else 'Pin to top',command=lambda:self.pin(s));m.add_command(label='Close',command=lambda:self.close(s));m.add_command(label='Move up',command=lambda:self.move(s,-1));m.add_command(label='Move down',command=lambda:self.move(s,1));m.tk_popup(event.x_root,event.y_root)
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
            data=dict(language=self.language,check_updates=bool(self.check_updates.get()),window=self.window_state(),profiles=[s.profile for s in self.sessions],closed=self.closed_profiles,active=self.sessions.index(self.active()) if self.active() else 0,ui_scale=UI_SCALE,fast_ui=True,v08_health_defaults=True)
            sig=json.dumps(data,ensure_ascii=False,sort_keys=True)
            if getattr(self,'_saved_signature',None)!=sig:save(data);self._saved_signature=sig
        except OSError as e:self.root.title(APP_NAME+' — settings not saved: '+str(e))
    def refresh_tabs(self):
        if hasattr(self,'external_drop'):self.external_drop.set_active(self.active())
        for s in self.sessions:
            text=('◆ ' if s.profile.get('pinned') else '')+('◉ ' if s.busy else '● ' if s.connected else '○ ')+s.profile['name']
            if getattr(s,'_tab_sig',None)!=text:
                self.notebook.tab(s,text=text);s._tab_sig=text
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
    PROBE_EVERY=10000
    def app_focused(self):
        try:return self.root.focus_displayof() is not None
        except (tk.TclError,KeyError):return False
    def probe_soon(self):
        if time.monotonic()-self.last_probe>3 and not self.probing:
            if self.probe_id:self.root.after_cancel(self.probe_id)
            self.probe_id=self.root.after(300,self.probe)
    def probe(self):
        self.probe_id=None
        if getattr(self,'shutting_down',False):return
        targets=[(s,s.profile['host'],s.profile['port']) for s in self.sessions if s.profile.get('host') and not s.connected and not s.busy]
        if targets and not self.probing and self.app_focused():
            self.probing=True;self.last_probe=time.monotonic()
            def work():
                results={}
                threads=[threading.Thread(target=lambda t=t:results.__setitem__(t[0],reachable(t[1],t[2])),daemon=True) for t in targets[:16]]
                for t in threads:t.start()
                for t in threads:t.join(3)
                self.probe_results.put(results)
            threading.Thread(target=work,daemon=True).start()
        self.probe_id=self.root.after(self.PROBE_EVERY,self.probe)
    def on_screen(self,x,y,w,h):
        """True when the window's title bar would be on a connected monitor."""
        if os.name=='nt':
            try:
                import ctypes,ctypes.wintypes as W
                user=ctypes.windll.user32
                return all(user.MonitorFromPoint(W.POINT(px,y+20),0) for px in (x+40,x+w-40))  # 0 = MONITOR_DEFAULTTONULL
            except Exception:pass
        sw,sh=self.root.winfo_screenwidth(),self.root.winfo_screenheight()
        return 0<=x and x+w<=sw and 0<=y and y+40<=sh
    def place_window(self,saved):
        """Open where it was last time if that place is still on a screen; otherwise centred."""
        root=self.root;self._normal_geometry=None
        try:
            x,y,w,h=(int(saved[k]) for k in ('x','y','w','h'))
            ok=w>=300 and h>=200 and self.on_screen(x,y,w,h)
        except (TypeError,KeyError,ValueError):ok=False
        if ok:
            root.tk.call('wm','geometry',root._w,f'{w}x{h}+{x}+{y}')  # saved in screen pixels, no DPI scaling
            if saved.get('zoomed'):root.after(0,lambda:root.state('zoomed'))
        else:
            # Centre on the main screen, before the window is first shown (no jump).
            sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
            w,h=min(round(1200*modern_ui.DPI),int(sw*.94)),min(round(780*modern_ui.DPI),int(sh*.9))
            x,y=max(0,(sw-w)//2),max(0,(sh-h)//2-20)
            root.tk.call('wm','geometry',root._w,f'{w}x{h}+{x}+{y}')
        root.bind('<Configure>',self.remember_geometry,add='+')
    def remember_geometry(self,event=None):
        if event is not None and event.widget is not self.root:return
        try:
            if self.root.state()=='normal':self._normal_geometry=self.root.tk.call('wm','geometry',self.root._w)
        except tk.TclError:pass
    def window_state(self):
        try:
            geo=self._normal_geometry or self.root.tk.call('wm','geometry',self.root._w)
            m=re.match(r'^(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)$',geo)
            if not m:return None
            return dict(w=int(m[1]),h=int(m[2]),x=int(m[3]),y=int(m[4]),zoomed=self.root.state()=='zoomed')
        except (tk.TclError,AttributeError):return None
    def check_for_update(self,manual=False):
        if getattr(self,'_update_checking',False):return
        self._update_checking=True
        if manual:self.update_status.set('Checking…');self.refresh_update_controls()
        def work():
            try:result=('ok',latest_release())
            except Exception as e:
                logger.info('Update check failed: %s',e);result=('error',None)
            self.update_results.put((manual,)+result)
        threading.Thread(target=work,daemon=True).start()
    def apply_update_results(self):
        while True:
            try:manual,state,found=self.update_results.get_nowait()
            except queue.Empty:return
            self._update_checking=False
            if state=='error':
                if manual:self.update_status.set('Could not check for updates')
            elif found and version_tuple(found[0])>version_tuple(APP_VERSION):
                self.update_info=found;self.update_status.set(f'Version {found[0]} is available')
                logger.info('Update available: %s',found[0])
            elif manual or not self.update_info:self.update_status.set('You have the latest version')
            if hasattr(self,'tabs'):self.tabs.show_update(f'New version {self.update_info[0]}' if self.update_info else None)
            self.refresh_update_controls()
    def open_update(self):
        import webbrowser
        webbrowser.open((self.update_info or (None,RELEASES_PAGE))[1])
    def refresh_update_controls(self):
        btn=getattr(self,'update_button',None)
        if btn is None or not btn.winfo_exists():return
        if self.update_info:btn.configure(text='Download',style='CardAccent.TButton',command=self.open_update)
        else:btn.configure(text='Check now',style='Card.TButton',command=lambda:self.check_for_update(True))
        btn.state(['disabled'] if getattr(self,'_update_checking',False) else ['!disabled'])
    def apply_probe_results(self):
        changed=False
        while True:
            try:results=self.probe_results.get_nowait()
            except queue.Empty:break
            self.probing=False
            for s,ok in results.items():
                if s not in self.sessions or s.connected:continue
                if s.reachable!=ok:s.set_reachable(ok);changed=True
                if ok and s.auto_connect():changed=True
        if changed:self.tabs.signature=None;self.refresh_tabs()
    def poll(self):
        try:self.apply_probe_results();self.apply_update_results();self.poll_events()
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
        deadline=time.monotonic()+.008;tabs_dirty=False;controls_dirty=set()
        for i in range(300):
            if i and time.monotonic()>=deadline:break
            try:s,event,args=self.events.get_nowait()
            except queue.Empty:break
            if s.closed:continue
            if event in ('connected','connectionstate','done','error'):tabs_dirty=True
            if event in ('connected','connectionstate','done','error','listing'):controls_dirty.add(s)
            if event in ('batchplan','scanissues','filestart','fileprogress','filecomplete','filefailed','transferresult','transferdone','done','error'):s._stats_dirty=True
            if event=='connected':
                if not s.disconnect_requested:s.set_connection_state(True)
            elif event=='connectionstate':s.set_connection_state(args[0] and not s.disconnect_requested)
            elif event=='notice':
                s.detail.set(args[0])
                if args[0].startswith('Connection lost'):s.status.set(args[0])
            elif event=='listing':
                p,entries,history=args;s.remote.show(p,entries,history!='fallback' and history)
                if history!='fallback':s.profile['remote']=p;self.persist()  # the server root after a failed open is not "the last folder"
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
                if lost and not args[2] and not s.disconnect_requested and operation=='Connecting…':s.connect_error=args[0]
                if lost:s.set_connection_state(False)
                s.status.set('Disconnected · error' if lost else 'Connected · operation failed');s.remote.path.set(s.remote.current or s.profile['remote'] or '/')
                if s.current_job:
                    s.current_job.setdefault('errors',[]).append(args[0]);s.batch.finish(False);s.failed.append(s.current_job);s.current_job=None;s.update_queue()
                if args[2] or s.disconnect_requested:s.want_connection=False;s.status.set('Disconnected' if s.disconnect_requested else 'Operation cancelled')
                elif args[1] and s.schedule_retry():pass
                elif operation=='Checking connection…':logger.warning('Idle health check failed: %s',args[0])
                else:s.show_errors([args[0]])
                if not lost and not args[2]:s.queue_paused=False;s.next_job()
        for s in controls_dirty:
            if not s.closed:s.update_controls()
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
    enable_dpi_awareness();root=tk.Tk();App(root);root.mainloop()
if __name__=='__main__':
    if '--self-test' in sys.argv:
        enable_dpi_awareness();root=tk.Tk();app=App(root);root.update();root.destroy()
    else:main()
