"""Native dark Tk controls and browser-like tab strip."""
import os, tkinter as tk
from tkinter import ttk
from ui_assets import ASSETS
BG='#10141c';PANEL='#171e29';FIELD='#222c3a';FG='#e7edf6';MUTED='#91a0b4';LINE='#2d394a';LIST_BG='#151c27'
# (style, background, foreground, weight, size at 100%)
TEXT_STYLES=[('Title.TLabel',BG,FG,'bold',16),('Subtitle.TLabel',BG,MUTED,'normal',10),('Section.TLabel',BG,FG,'bold',10),('Hint.TLabel',BG,MUTED,'normal',9),('Error.TLabel',BG,'#f08b91','normal',9),
             ('EmptyTitle.TLabel',LIST_BG,FG,'bold',13),('EmptyText.TLabel',LIST_BG,MUTED,'normal',10),('CardText.TLabel',PANEL,FG,'normal',10),('CardStrong.TLabel',PANEL,FG,'bold',10),
             ('Status.TLabel',BG,MUTED,'normal',10),('Step.TLabel',BG,'#8ab9ff','bold',12),('StepText.TLabel',BG,FG,'normal',11)]

def images(root):
    if not hasattr(root,'_localftp_images'):root._localftp_images={k:tk.PhotoImage(master=root,data=v) for k,v in ASSETS.items()}
    return root._localftp_images

def file_icons(root):return {k:images(root)[k] for k in ('folder','file','local','remote','brand','brand_large')}

def decorate(root,s,font):
    im=images(root);family=font[0]
    root._native_button_layout=s.layout('TButton');root._native_card_layout=s.layout('TFrame')
    s.configure('Card.TFrame',background=PANEL)
    for name in ('TButton','Accent.TButton','Nav.TButton','Tab.TButton','ActiveTab.TButton','CloseTab.TButton'):
        s.layout(name,root._native_button_layout);s.configure(name,foreground=FG,anchor='center')
    s.layout('Card.TFrame',root._native_card_layout)
    s.layout('Browser.TNotebook',[('Notebook.client',{'sticky':'nsew'})]);s.layout('Browser.TNotebook.Tab',[]);s.configure('Browser.TNotebook',tabmargins=0,borderwidth=0,background=BG)
    for name,bg,fg,weight,size in [('CardTitle.TLabel',PANEL,FG,'bold',11),('CardMuted.TLabel',PANEL,MUTED,'normal',9),('Metric.TLabel',PANEL,FG,'bold',11),('Address.TLabel',BG,FG,'normal',11),('Online.TLabel',BG,'#68d3a0','bold',11),('Offline.TLabel',BG,'#64748b','bold',11)]:s.configure(name,background=bg,foreground=fg,font=(family,size,weight))
    s.configure('Treeview',rowheight=29,background='#151c27',fieldbackground='#151c27',borderwidth=1,bordercolor=LINE);s.configure('Treeview.Heading',background='#222c3a',foreground='#b9c7d8',font=(family,9,'bold'),padding=(8,7));s.map('Treeview',background=[('selected','#27538b')],foreground=[('selected','#ffffff')]);s.configure('TPanedwindow',background=BG);s.configure('Sash',sashthickness=10)
    for name,color in [('File.Horizontal.TProgressbar','#4c91f0'),('Overall.Horizontal.TProgressbar','#63bfdb')]:s.configure(name,background=color,troughcolor='#273346',bordercolor='#273346',lightcolor=color,darkcolor=color,thickness=9,borderwidth=0)
    s.configure('TSeparator',background=LINE);s.configure('DropHint.TLabel',background=PANEL,foreground='#8ab9ff',font=(family,9,'bold'))
    # Simple-mode surfaces: dialogs, empty states and the compact transfer card.
    s.configure('Empty.TFrame',background=LIST_BG)
    for name,bg,fg,weight,size in TEXT_STYLES:s.configure(name,background=bg,foreground=fg,font=(family,size,weight))
    s.configure('Link.TButton',background=BG,foreground='#8ab9ff',padding=(0,4),anchor='w');s.configure('CardLink.TButton',background=PANEL,foreground='#8ab9ff',padding=(6,2))
    s.configure('Tile.Toolbutton',background=FIELD,foreground=FG,padding=(4,7),anchor='center',borderwidth=1,relief='flat',bordercolor=FIELD,lightcolor=FIELD,darkcolor=FIELD,font=(family,9))
    s.map('Tile.Toolbutton',background=[('selected','#2f5d96'),('active','#303c50')],foreground=[('selected','#ffffff')],bordercolor=[('selected','#6aa8ff')])
    s.configure('Danger.TButton',foreground='#ffb4b8')
    root._solid_layouts={name:s.layout(name) for name in ('TButton','Accent.TButton','Nav.TButton','Tab.TButton','ActiveTab.TButton','CloseTab.TButton','Card.TFrame')}

def set_fast_rendering(root,enabled):
    """Native solid surfaces avoid image-stretching overhead; keep dark palette."""
    s=ttk.Style(root)
    for name in root._solid_layouts:
        native=root._native_card_layout if name=='Card.TFrame' else root._native_button_layout
        s.layout(name,native)
    for name,color,hover in [('TButton',FIELD,'#394457'),('Nav.TButton',FIELD,'#394457'),('Accent.TButton','#354d77','#46669b'),('Tab.TButton',PANEL,'#303949'),('ActiveTab.TButton','#354b70','#46669b'),('CloseTab.TButton',PANEL,'#303949')]:
        s.configure(name,background=color,borderwidth=0,relief='flat',lightcolor=color,darkcolor=color);s.map(name,background=[('disabled',PANEL),('pressed','#25374e'),('active',hover)],foreground=[('disabled','#626f82')])
    for name,color in [('Link.TButton',BG),('CardLink.TButton',PANEL)]:
        s.configure(name,background=color,borderwidth=0,relief='flat',lightcolor=color,darkcolor=color);s.map(name,background=[('active',color),('pressed',color)],foreground=[('active','#b8d4ff'),('disabled','#626f82')])

class TabStrip(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent);self.app=app;self.signature=None;self.buttons={};self.selected=None
        ttk.Button(self,text='‹',width=2,style='Nav.TButton',command=lambda:self.canvas.xview_scroll(-3,'units')).pack(side='left',padx=(0,3))
        ttk.Button(self,text='＋',width=3,style='Nav.TButton',command=app.new).pack(side='right',padx=(5,0));ttk.Button(self,text='›',width=2,style='Nav.TButton',command=lambda:self.canvas.xview_scroll(3,'units')).pack(side='right',padx=(3,0))
        self.canvas=tk.Canvas(self,bg=BG,height=43,highlightthickness=0,bd=0,xscrollincrement=24);self.canvas.pack(side='left',fill='x',expand=True);self.inner=ttk.Frame(self.canvas);self.win=self.canvas.create_window(0,0,anchor='nw',window=self.inner);self.inner.bind('<Configure>',self.resize);self.canvas.bind('<Configure>',self.resize);self.canvas.bind('<MouseWheel>',lambda e:self.canvas.xview_scroll(-1 if e.delta>0 else 1,'units'));self.canvas.bind('<Button-4>',lambda e:self.canvas.xview_scroll(-1,'units'));self.canvas.bind('<Button-5>',lambda e:self.canvas.xview_scroll(1,'units'))
    def resize(self,event=None):
        region=self.canvas.bbox('all') or (0,0,0,0);height=max(27,round(39*getattr(self.app.root,'_ui_percent',85)/100),self.inner.winfo_reqheight());state=(region,height)
        if getattr(self,'_geometry_state',None)!=state:self.canvas.configure(scrollregion=region,height=height);self._geometry_state=state
    def render(self):
        app=self.app;active=app.active();sig=tuple((str(s),s.profile['name'],s.profile.get('device'),s.profile.get('pinned'),s.connected,s.busy,s is active) for s in app.sessions)
        if sig==self.signature:return
        self.signature=sig;changed=self.selected is not active;self.selected=active
        structure=tuple(app.sessions)
        if structure!=getattr(self,'structure',None):
            self.structure=structure
            for w in self.inner.winfo_children():w.destroy()
            self.buttons={};self.labels={};self.label_state={}
            for s in app.sessions:
                tab=ttk.Frame(self.inner);tab.pack(side='left',padx=(0,4));self.buttons[s]=tab
                b=ttk.Button(tab,compound='left',command=lambda s=s:app.select_tab(s));b.pack(side='left');self.labels[s]=b
                x=ttk.Button(tab,text='×',width=2,style='CloseTab.TButton',command=lambda s=s:app.close(s));x.pack(side='left',padx=(1,0))
                for w in (b,x):w.bind('<Button-3>',lambda e,s=s:app.menu_for(s,e));w.bind('<Button-2>',lambda e,s=s:app.close(s))
            if not app.sessions:ttk.Label(self.inner,text='Start',padding=(12,9),style='Muted.TLabel').pack(side='left')
        for s in app.sessions:
            st='ActiveTab.TButton' if s is active else 'Tab.TButton';name=s.profile['name'];name=name if len(name)<=23 else name[:21]+'…';prefix=('◆ ' if s.profile.get('pinned') else '')+('◉ ' if s.busy else '● ' if s.connected else '○ ')
            image=app.icons.get(s.profile.get('device'),app.icons['Other']);state=(prefix+name,str(image),st)
            if self.label_state.get(s)!=state:self.labels[s].configure(text=state[0],image=image,style=st);self.label_state[s]=state
        if changed or not hasattr(self,'_layout_pending'):
            if not getattr(self,'_layout_pending',False):
                self._layout_pending=True;self.after_idle(self.reveal_active)
    def reveal_active(self):
        self._layout_pending=False;self.resize();active=self.selected
        if active in self.buttons:
            w=self.buttons[active];left=w.winfo_x();right=left+w.winfo_width();view=self.canvas.canvasx(0);width=self.canvas.winfo_width();total=max(1,self.inner.winfo_reqwidth())
            if left<view:self.canvas.xview_moveto(left/total)
            elif right>view+width:self.canvas.xview_moveto(max(0,right-width)/total)

def dark_titlebar(root):
    if os.name!='nt':return
    def apply():
        try:
            import ctypes
            hwnd=ctypes.windll.user32.GetParent(root.winfo_id());v=ctypes.c_int(1)
            for attr in (20,19):
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,attr,ctypes.byref(v),ctypes.sizeof(v))==0:break
        except Exception:pass
    root.after(100,apply)


def set_default_font(root,font):
    """Only classic Tk widgets read the option database font. A '*Font' pattern
    would also pin every ttk widget's -font and silently override style fonts."""
    for cls in ('Label','Button','Entry','Text','Listbox','Menu','Checkbutton','Radiobutton','Message','Spinbox','Menubutton','LabelFrame'):root.option_add(f'*{cls}.font',font)


def apply_scale(root,percent):
    """Adjust content density independently of OS DPI; no reconnect/rebuild needed."""
    import tkinter.font as tkfont
    ratio=percent/100; s=ttk.Style(root);family='Segoe UI' if os.name=='nt' else 'DejaVu Sans'
    def f(n,weight='normal'):return (family,max(7,round(n*ratio)),weight)
    def px(n):return max(1,round(n*ratio))
    set_default_font(root,f(10))
    for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont','TkCaptionFont','TkSmallCaptionFont','TkIconFont','TkTooltipFont'):
        try:tkfont.nametofont(name,root=root).configure(family=family,size=f(10)[1])
        except tk.TclError:pass
    s.configure('.',font=f(10));s.configure('Header.TLabel',font=f(9,'bold'))
    for name,n,weight in [('CardTitle.TLabel',11,'bold'),('CardMuted.TLabel',9,'normal'),('DropHint.TLabel',9,'bold'),('Metric.TLabel',11,'bold'),('Address.TLabel',11,'normal'),('Online.TLabel',11,'bold'),('Offline.TLabel',11,'bold')]:s.configure(name,font=f(n,weight))
    for name,bg,fg,weight,n in TEXT_STYLES:s.configure(name,font=f(n,weight))
    s.configure('Link.TButton',padding=(0,px(4)),font=f(10));s.configure('CardLink.TButton',padding=(px(6),px(2)),font=f(9));s.configure('Tile.Toolbutton',padding=(px(4),px(7)),font=f(9))
    for name,a,b in [('TButton',10,6),('Accent.TButton',12,6),('Nav.TButton',6,4),('Tab.TButton',8,4),('ActiveTab.TButton',8,4),('CloseTab.TButton',5,4)]:s.configure(name,padding=(px(a),px(b)),font=f(10))
    s.configure('TEntry',padding=px(6));s.configure('TCombobox',padding=px(4));s.configure('Treeview',rowheight=max(20,px(29)),font=f(10));s.configure('Treeview.Heading',font=f(9,'bold'),padding=(px(8),px(7)))
    for name in ('File.Horizontal.TProgressbar','Overall.Horizontal.TProgressbar'):s.configure(name,thickness=px(9))
    s.configure('Sash',sashthickness=px(8))
    root._ui_percent=percent
    def walk(parent):
        for child in parent.winfo_children():
            if isinstance(child,tk.Label):
                child.configure(font=f(17,'bold') if child.cget('text').strip()=='LANward' else f(10))
            walk(child)
    walk(root)
