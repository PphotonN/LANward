"""Fluent (Windows 11 Settings) look for Tk, in the style of the Prostir+ settings:
a #202020 page, rounded #2b2b2b cards, the #60cdff accent, toggle switches,
Segoe UI Variable text and Segoe Fluent Icons glyphs. Rounded shapes are
antialiased images used as ttk 9-slice elements, generated once at start-up."""
import os, tkinter as tk, tkinter.font as tkfont
from tkinter import ttk
from ui_assets import ASSETS
import fluent_icons
import re

# ---- display scaling ---------------------------------------------------------------------------
# LANward declares itself DPI aware, so Windows no longer stretches a 96-dpi bitmap of the
# window (that stretch was what made everything look soft at 125-200% scaling). Tk scales point
# sized fonts by itself; pixel paddings, window sizes and images are scaled here by DPI.
DPI=1.0
SCALED_OPTIONS=('padding','padx','pady','ipadx','ipady','wraplength')

def enable_dpi_awareness():
    """Call before the first tk.Tk()."""
    if os.name!='nt':return
    import ctypes
    try:ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:ctypes.windll.user32.SetProcessDPIAware()
        except Exception:pass

def _scaled(value):
    if isinstance(value,bool):return value
    if isinstance(value,(int,float)):return round(value*DPI)
    if isinstance(value,(tuple,list)) and value and all(isinstance(v,(int,float)) and not isinstance(v,bool) for v in value):return tuple(round(v*DPI) for v in value)
    if isinstance(value,str) and re.fullmatch(r'\d+( \d+)*',value):return ' '.join(str(round(int(v)*DPI)) for v in value.split())
    return value

def install_dpi(root):
    """Measure the display scale once and scale pixel options from then on."""
    global DPI
    if getattr(tk,'_lanward_dpi',False):return
    try:DPI=max(1.0,round(root.winfo_fpixels('1i')/96,2))
    except tk.TclError:DPI=1.0
    if DPI<1.1:DPI=1.0;return
    tk._lanward_dpi=True
    original=tk.Misc._options
    def _options(self,cnf,kw=None):
        cnf=dict(tk._cnfmerge((cnf,kw)) if kw else tk._cnfmerge(cnf) or {})
        for key in SCALED_OPTIONS:
            if key in cnf:cnf[key]=_scaled(cnf[key])
        return original(self,cnf)
    tk.Misc._options=_options
    column=ttk.Treeview.column
    def scaled_column(self,col,option=None,**kw):
        for key in ('width','minwidth'):
            if isinstance(kw.get(key),int):kw[key]=round(kw[key]*DPI)
        return column(self,col,option,**kw)
    ttk.Treeview.column=scaled_column
    geometry=tk.Wm.wm_geometry
    def wm_geometry(self,newGeometry=None):
        if isinstance(newGeometry,str):
            m=re.match(r'^(\d+)x(\d+)(.*)$',newGeometry)
            if m:
                w=min(round(int(m[1])*DPI),int(self.winfo_screenwidth()*.94));h=min(round(int(m[2])*DPI),int(self.winfo_screenheight()*.9))
                newGeometry=f'{w}x{h}{m[3]}'
        return geometry(self,newGeometry)
    tk.Wm.wm_geometry=tk.Wm.geometry=wm_geometry
    minsize=tk.Wm.wm_minsize
    def wm_minsize(self,width=None,height=None):
        if isinstance(width,int) and isinstance(height,int):width,height=round(width*DPI),round(height*DPI)
        return minsize(self,width,height)
    tk.Wm.wm_minsize=tk.Wm.minsize=wm_minsize

PAGE='#202020';CARD='#2b2b2b';CARD_STROKE='#1d1d1d';CONTROL='#2d2d2d';CONTROL_HOVER='#323232';CONTROL_CARD='#373737';CONTROL_CARD_HOVER='#3d3d3d'
STROKE='#383838';STROKE_CARD='#444444';TEXT='#ffffff';TEXT2='#c9c9c9';MUTED='#9e9e9e';DISABLED='#6b6b6b'
ACCENT='#60cdff';ACCENT_HOVER='#5bbae6';ACCENT_PRESSED='#4fa3cc';ACCENT_TEXT='#000000';ACCENT_DISABLED='#3a3a3a'
NAV_HOVER='#2d2d2d';NAV_SELECTED='#2d2d2d';SELECT='#414141';DANGER='#ff99a4';SUCCESS='#6ccb5f';FLYOUT='#2c2c2c';TRACK='#454545'
# Names kept for the rest of the app.
BG=PAGE;PANEL=CARD;FIELD=CONTROL;FG=TEXT;LINE=STROKE;LIST_BG=CARD

# Segoe Fluent Icons / MDL2 code points.
GLYPH=dict(back='\ue72b',forward='\ue72a',up='\ue74a',refresh='\ue72c',add='\ue710',settings='\ue713',search='\ue721',folder='\ue8b7',
           newfolder='\ue8f4',pc='\ue7f4',more='\ue712',upload='\ue898',download='\ue896',stop='\ue71a',queue='\ue8fd',info='\ue946',
           down='\ue70d',right='\ue76c',close='\ue8bb',connect='\ue703',wifi='\ue701',error='\ue783',check='\ue73e',game='\ue7fc',
           help='\ue897',language='\ue774',keyboard='\ue765',log='\ue7c3',restore='\ue7a7',device='\ue772',sync='\ue895')

# (style, background, foreground, font kind, size in points at 100%)
TEXT_STYLES=[('TLabel',PAGE,TEXT,'text',10.5),('Muted.TLabel',PAGE,MUTED,'text',10),('Header.TLabel',PAGE,MUTED,'semi',9),
             ('Title.TLabel',PAGE,TEXT,'display',21),('Subtitle.TLabel',PAGE,TEXT2,'text',10.5),('Section.TLabel',PAGE,TEXT,'semi',10.5),
             ('Hint.TLabel',PAGE,MUTED,'text',9.5),('Error.TLabel',PAGE,DANGER,'text',10),('Status.TLabel',PAGE,TEXT2,'text',10.5),
             ('Step.TLabel',CARD,ACCENT,'display',15),('StepText.TLabel',CARD,TEXT,'text',10.5),('AppTitle.TLabel',PAGE,TEXT,'semi',10.5),
             ('NavGroup.TLabel',PAGE,MUTED,'text',9),('Address.TLabel',PAGE,TEXT,'display',18),('Online.TLabel',PAGE,SUCCESS,'text',10),
             ('Offline.TLabel',PAGE,'#8a8a8a','text',10),('Busy.TLabel',PAGE,ACCENT,'text',10),('Icon.TLabel',PAGE,TEXT,'icons',12),
             ('CardTitle.TLabel',CARD,TEXT,'semi',10.5),('CardText.TLabel',CARD,TEXT,'text',10.5),('CardStrong.TLabel',CARD,TEXT,'semi',10.5),
             ('CardMuted.TLabel',CARD,MUTED,'text',9),('CardDesc.TLabel',CARD,TEXT2,'text',9),('CardIcon.TLabel',CARD,TEXT,'icons',13),
             ('CardError.TLabel',CARD,DANGER,'text',9.5),('Metric.TLabel',CARD,TEXT,'semi',11),('DropHint.TLabel',CARD,ACCENT,'semi',9),
             ('EmptyTitle.TLabel',CARD,TEXT,'display',14),('EmptyText.TLabel',CARD,TEXT2,'text',10),('EmptyIcon.TLabel',CARD,MUTED,'icons',26)]

def images(root):
    if not hasattr(root,'_localftp_images'):root._localftp_images={k:tk.PhotoImage(master=root,data=v) for k,v in ASSETS.items()}
    return root._localftp_images

def file_icons(root):
    """Vector icons drawn for the current DPI (the old 16 px bitmaps looked soft and dated)."""
    icons={k:images(root)[k] for k in ('local','remote')}
    row=px(root,18)
    icons.update(folder=fluent_icons.folder_icon(root,row,CARD,px(root,8)),file=fluent_icons.file_icon(root,row,CARD,px(root,8)),
                 brand=fluent_icons.brand_icon(root,px(root,30),PAGE),brand_large=fluent_icons.brand_icon(root,64,PAGE))
    return icons

def device_icon(root,name,size,bg=PAGE):return fluent_icons.device_icon(root,name,px(root,size),bg)

def font_families(root):
    if not hasattr(root,'_fluent_families'):
        have=set(tkfont.families(root));fallback='Segoe UI' if os.name=='nt' else 'DejaVu Sans'
        pick=lambda *names:next((n for n in names if n in have),None)
        text=pick('Segoe UI Variable Text','Segoe UI') or fallback
        semi=pick('Segoe UI Variable Text Semibold','Segoe UI Semibold')
        display=pick('Segoe UI Variable Display Semib','Segoe UI Variable Display Semibold','Segoe UI Semibold')
        root._fluent_families=dict(text=(text,'normal'),semi=(semi,'normal') if semi else (text,'bold'),display=(display,'normal') if display else (text,'bold'),
                                   icons=(pick('Segoe Fluent Icons','Segoe MDL2 Assets') or fallback,'normal'))
    return root._fluent_families

def font(root,kind='text',size=10.5):
    family,weight=font_families(root)[kind];ratio=getattr(root,'_ui_percent',85)/100
    return (family,max(7,round(size*ratio)),weight)

def px(root,n):return max(1,round(n*getattr(root,'_ui_percent',85)/100*DPI))

def has_glyphs(root):return 'Segoe' in font_families(root)['icons'][0]

# ---- antialiased shapes ------------------------------------------------------------------------

def _rgb(c):c=c.lstrip('#');return tuple(int(c[i:i+2],16) for i in (0,2,4))
def _hex(c):return '#%02x%02x%02x'%tuple(max(0,min(255,round(v))) for v in c)

def rounded(x0,y0,x1,y1,r):
    def inside(px_,py_):
        if px_<x0 or px_>x1 or py_<y0 or py_>y1:return False
        cx=min(max(px_,x0+r),x1-r);cy=min(max(py_,y0+r),y1-r)
        return (px_-cx)**2+(py_-cy)**2<=r*r
    return inside

def circle(cx,cy,r):return lambda x,y:(x-cx)**2+(y-cy)**2<=r*r
def band(y0):return lambda x,y:y>=y0

def paint(root,w,h,layers,bg,ss=4):
    """layers: [(shape(x,y)->bool, colour, clip shape or None)] painted in order over bg."""
    bg=_rgb(bg);layers=[(shape,_rgb(color),clip) for shape,color,clip in layers];rows=[]
    def at(fx,fy):
        c=bg
        for shape,color,clip in layers:
            if shape(fx,fy) and (clip is None or clip(fx,fy)):c=color
        return c
    n=ss*ss
    for y in range(h):
        row=[]
        for x in range(w):
            # Pixels whose corners agree are flat: skip the supersampling there.
            c=at(x+.5,y+.5)
            if at(x+.02,y+.02)==c and at(x+.98,y+.02)==c and at(x+.02,y+.98)==c and at(x+.98,y+.98)==c:row.append(_hex(c));continue
            acc=[0.,0.,0.]
            for sy in range(ss):
                for sx in range(ss):
                    q=at(x+(sx+.5)/ss,y+(sy+.5)/ss);acc[0]+=q[0];acc[1]+=q[1];acc[2]+=q[2]
            row.append(_hex((acc[0]/n,acc[1]/n,acc[2]/n)))
        rows.append('{'+' '.join(row)+'}')
    img=tk.PhotoImage(master=root,width=w,height=h);img.put(' '.join(rows));return img

def box(root,r,fill,stroke,outside,bw=1,focus=None,focus_w=2,centre=120):
    """Square 9-slice source: rounded rectangle with a 1px stroke and an optional focus underline."""
    n=2*r+8;outer=rounded(0,0,n,n,r);layers=[(outer,stroke,None),(rounded(bw,bw,n-bw,n-bw,max(0,r-bw)),fill,None)]
    if focus:layers.append((band(n-focus_w),focus,outer))
    return expand(root,paint(root,n,n,layers,outside),r+3,centre)

def expand(root,small,b,centre=120):
    """ttk tiles (not stretches) the middle of a 9-slice image. Widen the
    middle with Tk's own copy so a big card is drawn in a few pieces, not thousands."""
    n=small.width();N=2*b+centre;big=tk.PhotoImage(master=root,width=N,height=N)
    spans=lambda: ((0,b,0,b),(b,n-b,b,N-b),(n-b,n,N-b,N))
    for sx0,sx1,dx0,dx1 in spans():
        for sy0,sy1,dy0,dy1 in spans():big.tk.call(big,'copy',small,'-from',sx0,sy0,sx1,sy1,'-to',dx0,dy0,dx1,dy1)
    return big

def switch(root,on,hover,disabled,surface,w,h):
    r=h/2;track=rounded(0,0,w,h,r);inner=rounded(1,1,w-1,h-1,r-1);knob=(h*.3 if not hover else h*.35)
    if on:
        fill=ACCENT_DISABLED if disabled else ACCENT_HOVER if hover else ACCENT
        layers=[(track,fill,None),(circle(w-r,r,knob),'#a0a0a0' if disabled else ACCENT_TEXT,None)]
    else:
        line=DISABLED if disabled else TEXT2
        layers=[(track,line,None),(inner,'#353535' if hover and not disabled else surface,None),(circle(r,r,knob),line,None)]
    gap=round(h*.6);img=paint(root,w+gap,h,layers,surface);return img

# ---- theme -------------------------------------------------------------------------------------

def set_default_font(root,value):
    """Only classic Tk widgets read the option database font. A '*Font' pattern
    would also pin every ttk widget's -font and silently override style fonts."""
    for cls in ('Label','Button','Entry','Text','Listbox','Menu','Checkbutton','Radiobutton','Message','Spinbox','Menubutton','LabelFrame'):root.option_add(f'*{cls}.font',value)

def _button(s,style,element,padding_name='Button'):
    s.layout(style,[(element,{'sticky':'nsew','children':[(f'{padding_name}.padding',{'sticky':'nsew','children':[(f'{padding_name}.label',{'sticky':'nsew'})]})]})])

def _elements(root,s):
    """Create the image elements once per Tk interpreter."""
    if getattr(root,'_fluent_elements',False):return
    keep=root._fluent_images=[];r=px(root,6) if px(root,6)>3 else 4;rc=px(root,8)
    def el(name,imgs,border,**kw):
        keep.extend(i for i in imgs if not isinstance(i,str));first,rest=imgs[0],imgs[1:]
        if 'width' not in kw:
            edge=border if isinstance(border,int) else max(border)
            kw.update(width=min(first.width(),2*edge+2),height=min(first.height(),2*edge+2))
        s.element_create(name,'image',first,*[(rest[i],rest[i+1]) for i in range(0,len(rest),2)],border=border,sticky='nsew',**kw)
    b=r+3
    for surface,prefix,fill,hover in ((PAGE,'Page',CONTROL,CONTROL_HOVER),(CARD,'Card',CONTROL_CARD,CONTROL_CARD_HOVER)):
        stroke=STROKE if surface==PAGE else STROKE_CARD
        el(f'{prefix}.button',[box(root,r,fill,stroke,surface),'pressed',box(root,r,surface,stroke,surface),'active',box(root,r,hover,stroke,surface),'disabled',box(root,r,fill,surface,surface)],b)
        el(f'{prefix}.accent',[box(root,r,ACCENT,ACCENT,surface),'disabled',box(root,r,ACCENT_DISABLED,ACCENT_DISABLED,surface),'pressed',box(root,r,ACCENT_PRESSED,ACCENT_PRESSED,surface),'active',box(root,r,ACCENT_HOVER,ACCENT_HOVER,surface)],b)
        el(f'{prefix}.ghost',[box(root,r,surface,surface,surface),'pressed',box(root,r,surface,surface,surface),'active',box(root,r,NAV_HOVER if surface==PAGE else CONTROL_CARD,NAV_HOVER if surface==PAGE else CONTROL_CARD,surface)],b)
        el(f'{prefix}.field',[box(root,r,fill,stroke,surface),'focus',box(root,r,'#1f1f1f' if surface==PAGE else '#262626',stroke,surface,focus=ACCENT,focus_w=max(2,px(root,2))),'disabled',box(root,r,surface,stroke,surface),'hover',box(root,r,hover,stroke,surface)],b)
        el(f'{prefix}.tile',[box(root,rc,fill,stroke,surface),'selected',box(root,rc,fill,ACCENT,surface,bw=2),'active',box(root,rc,hover,stroke,surface)],rc+3)
    # Cards fill most of the window: a big middle means a maximised card is drawn in a few
    # tiles, not hundreds, so the window repaints fast instead of flashing black (~4 MB, once).
    el('Fluent.card',[box(root,rc,CARD,CARD_STROKE,PAGE,centre=1000)],rc+3)
    t=max(4,px(root,6))
    for orient in ('V','H'):
        w,h=(t,4*t) if orient=='V' else (4*t,t);shape=rounded(0,0,w,h,t/2)
        el(f'Fluent.{orient}thumb',[paint(root,w,h,[(shape,'#6a6a6a',None)],CARD),'active',paint(root,w,h,[(shape,'#9a9a9a',None)],CARD)],(0,t//2+1) if orient=='V' else (t//2+1,0))
    h=max(3,px(root,4));w=4*h
    el('Fluent.trough',[paint(root,w,h,[(rounded(0,0,w,h,h/2),TRACK,None)],CARD)],(h//2+1,0))
    el('Fluent.pbar',[paint(root,w,h,[(rounded(0,0,w,h,h/2),ACCENT,None)],CARD)],(h//2+1,0))
    sw,sh=px(root,40),px(root,20)
    for surface,prefix in ((PAGE,'Page'),(CARD,'Card')):
        imgs=[switch(root,False,False,False,surface,sw,sh)]
        for state,args in (('disabled selected',(True,False,True)),('disabled',(False,False,True)),('selected active',(True,True,False)),('selected',(True,False,False)),('active',(False,True,False))):
            imgs+= [state,switch(root,*args,surface,sw,sh)]
        keep.extend(i for i in imgs if not isinstance(i,str))
        s.element_create(f'{prefix}.switch','image',imgs[0],*[(*imgs[i].split(),imgs[i+1]) for i in range(1,len(imgs),2)],sticky='')
    root._fluent_elements=True

def dark_window_class(root,color=None):
    """Windows fills a newly exposed area (e.g. while maximising) with the window class brush
    before Tk repaints it. Tk leaves that brush empty, which shows as black; use the page colour."""
    if os.name!='nt' or getattr(root,'_dark_class',False):return
    try:
        import ctypes
        u=ctypes.windll.user32;g=ctypes.windll.gdi32
        u.GetParent.restype=ctypes.c_void_p;u.GetParent.argtypes=[ctypes.c_void_p]
        u.SetClassLongPtrW.restype=ctypes.c_void_p;u.SetClassLongPtrW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p]
        g.CreateSolidBrush.restype=ctypes.c_void_p
        r,gg,b=_rgb(color or PAGE);brush=g.CreateSolidBrush(r|(gg<<8)|(b<<16))
        root.update_idletasks();child=root.winfo_id();wrapper=u.GetParent(child)
        for hwnd in (child,wrapper):
            if hwnd:u.SetClassLongPtrW(hwnd,-10,brush)  # GCLP_HBRBACKGROUND, shared by every LANward window
        root._dark_class=True
    except Exception:pass

def decorate(root,s,_font=None):
    """Apply the Fluent theme. Safe to call more than once."""
    s.theme_use('clam');_elements(root,s);root.configure(bg=PAGE);dark_window_class(root);f=lambda kind='text',size=10.5:font(root,kind,size)
    set_default_font(root,f())
    for opt,value in (('*Menu.background',FLYOUT),('*Menu.foreground',TEXT),('*Menu.activeBackground','#3d3d3d'),('*Menu.activeForeground',TEXT),('*Menu.relief','flat'),('*Menu.borderWidth',1),('*Menu.activeBorderWidth',0),
                      ('*TCombobox*Listbox.background',FLYOUT),('*TCombobox*Listbox.foreground',TEXT),('*TCombobox*Listbox.selectBackground','#3d3d3d'),('*TCombobox*Listbox.selectForeground',TEXT),('*TCombobox*Listbox.borderWidth',0)):
        root.option_add(opt,value)
    s.configure('.',background=PAGE,foreground=TEXT,font=f(),bordercolor=STROKE,lightcolor=PAGE,darkcolor=PAGE,troughcolor=PAGE,fieldbackground=CONTROL,insertcolor=TEXT,selectbackground='#0a5a85',selectforeground=TEXT,focuscolor=PAGE)
    s.configure('TFrame',background=PAGE);s.configure('Panel.TFrame',background=CARD);s.configure('Empty.TFrame',background=CARD)
    s.layout('Card.TFrame',[('Fluent.card',{'sticky':'nsew'})]);s.configure('Card.TFrame',background=CARD)
    for name,bg,fg,kind,size in TEXT_STYLES:s.configure(name,background=bg,foreground=fg,font=f(kind,size))
    pad=(px(root,12),px(root,5));icon_pad=(px(root,8),px(root,5))
    for style,element,fg,kind,padding in (('TButton','Page.button',TEXT,'text',pad),('Accent.TButton','Page.accent',ACCENT_TEXT,'text',pad),('Card.TButton','Card.button',TEXT,'text',pad),
                                          ('CardAccent.TButton','Card.accent',ACCENT_TEXT,'text',pad),('Icon.TButton','Page.ghost',TEXT,'icons',icon_pad),('Nav.TButton','Card.ghost',TEXT,'icons',icon_pad),
                                          ('CardIcon.TButton','Card.ghost',TEXT,'icons',icon_pad),('Link.TButton','Page.ghost',ACCENT,'text',(px(root,4),px(root,4))),('CardLink.TButton','Card.ghost',ACCENT,'text',(px(root,6),px(root,3))),
                                          ('Danger.TButton','Page.button',DANGER,'text',pad)):
        _button(s,style,element);s.configure(style,foreground=fg,font=f(kind,10.5 if kind=='text' else 11),padding=padding,anchor='center')
        s.map(style,foreground=[('disabled',DISABLED if 'accent' not in element else '#7a7a7a'),('pressed',TEXT2 if 'accent' not in element else '#1a1a1a')])
    for name in ('Icon.TButton','Nav.TButton','CardIcon.TButton','Link.TButton','CardLink.TButton'):s.configure(name,width=0)  # clam's default is 11 characters
    s.configure('Link.TButton',anchor='w');s.map('Link.TButton',foreground=[('active','#99dbff'),('disabled',DISABLED)])
    for style,element in (('Tile.Toolbutton','Card.tile'),('PageTile.Toolbutton','Page.tile')):
        _button(s,style,element,'Toolbutton');s.configure(style,foreground=TEXT,font=f('text',9.5),padding=(px(root,6),px(root,10)),anchor='center');s.map(style,foreground=[('disabled',DISABLED)])
    for style,element in (('TEntry','Page.field'),('Card.TEntry','Card.field')):
        s.layout(style,[(element,{'sticky':'nsew','children':[('Entry.padding',{'sticky':'nsew','children':[('Entry.textarea',{'sticky':'nsew'})]})]})])
        s.configure(style,foreground=TEXT,insertcolor=TEXT,padding=(px(root,10),px(root,6)),selectbackground='#0a5a85',selectforeground=TEXT);s.map(style,foreground=[('disabled',DISABLED)])
    for style,element,surface in (('TCombobox','Page.field',CONTROL),('Card.TCombobox','Card.field',CONTROL_CARD)):
        s.layout(style,[(element,{'sticky':'nsew','children':[('Combobox.downarrow',{'side':'right','sticky':'ns'}),('Combobox.padding',{'expand':'1','sticky':'nsew','children':[('Combobox.textarea',{'sticky':'nsew'})]})]})])
        s.configure(style,foreground=TEXT,background=surface,arrowcolor=TEXT2,bordercolor=surface,lightcolor=surface,darkcolor=surface,padding=(px(root,10),px(root,5)),arrowsize=px(root,14),selectbackground=surface,selectforeground=TEXT,fieldbackground=surface)
        s.map(style,foreground=[('readonly',TEXT),('disabled',DISABLED)],selectbackground=[('readonly',surface)],selectforeground=[('readonly',TEXT)],fieldbackground=[('readonly',surface)],background=[('active',surface),('pressed',surface)],arrowcolor=[('active',TEXT)])
    for style,element,bg in (('TCheckbutton','Page.switch',PAGE),('Card.TCheckbutton','Card.switch',CARD)):
        s.layout(style,[('Checkbutton.padding',{'sticky':'nsew','children':[(element,{'side':'left','sticky':''}),('Checkbutton.label',{'side':'left','sticky':'nsew'})]})])
        s.configure(style,background=bg,foreground=TEXT,font=f(),padding=(0,px(root,3)));s.map(style,background=[('active',bg)],foreground=[('disabled',DISABLED)])
    s.layout('Treeview',[('Treeview.treearea',{'sticky':'nsew'})])
    s.configure('Treeview',background=CARD,fieldbackground=CARD,foreground=TEXT,borderwidth=0,rowheight=px(root,34),font=f())
    s.map('Treeview',background=[('selected',SELECT)],foreground=[('selected',TEXT)])
    s.configure('Treeview.Heading',background=CARD,foreground=MUTED,font=f('semi',9),relief='flat',borderwidth=0,lightcolor=CARD,darkcolor=CARD,bordercolor=CARD,padding=(px(root,8),px(root,6)))
    s.map('Treeview.Heading',background=[('active',CARD)],foreground=[('active',TEXT)])
    s.layout('Vertical.TScrollbar',[('Vertical.Scrollbar.trough',{'sticky':'ns','children':[('Fluent.Vthumb',{'expand':'1','sticky':'nsew'})]})])
    s.layout('Horizontal.TScrollbar',[('Horizontal.Scrollbar.trough',{'sticky':'ew','children':[('Fluent.Hthumb',{'expand':'1','sticky':'nsew'})]})])
    for name in ('Vertical.TScrollbar','Horizontal.TScrollbar'):s.configure(name,troughcolor=CARD,background=CARD,bordercolor=CARD,lightcolor=CARD,darkcolor=CARD,gripcount=0)
    for name in ('Horizontal.TProgressbar','File.Horizontal.TProgressbar','Overall.Horizontal.TProgressbar'):
        s.layout(name,[('Fluent.trough',{'sticky':'ew','children':[('Fluent.pbar',{'side':'left','sticky':'ns'})]})])
        s.configure(name,background=ACCENT,troughcolor=TRACK,bordercolor=CARD,lightcolor=ACCENT,darkcolor=ACCENT,thickness=px(root,4),borderwidth=0)
    s.configure('TPanedwindow',background=PAGE);s.configure('Sash',sashthickness=px(root,12),background=PAGE,lightcolor=PAGE,bordercolor=PAGE)
    s.configure('TSeparator',background=STROKE)
    s.layout('Browser.TNotebook',[('Notebook.client',{'sticky':'nsew'})]);s.layout('Browser.TNotebook.Tab',[]);s.configure('Browser.TNotebook',tabmargins=0,borderwidth=0,background=PAGE)
    s.configure('Browser.TNotebook',lightcolor=PAGE,darkcolor=PAGE,bordercolor=PAGE)

def set_fast_rendering(root,enabled):
    """Kept for compatibility; the Fluent theme has a single rendering mode."""

def apply_scale(root,percent):
    """Fixed content density, independent of OS DPI. Re-applies fonts and paddings."""
    root._ui_percent=percent
    for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont','TkCaptionFont','TkSmallCaptionFont','TkIconFont','TkTooltipFont'):
        try:
            family,size,_=font(root);tkfont.nametofont(name,root=root).configure(family=family,size=size)
        except tk.TclError:pass
    decorate(root,ttk.Style(root))

def dark_titlebar(window):
    """Dark Windows title bar in the page colour (Windows 11 caption colour; Windows 10 dark mode)."""
    if os.name!='nt':return
    def apply():
        try:
            import ctypes
            hwnd=ctypes.windll.user32.GetParent(window.winfo_id())
            for attr,value in ((20,1),(19,1),(35,0x00202020)):
                v=ctypes.c_int(value);ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,attr,ctypes.byref(v),ctypes.sizeof(v))
        except Exception:pass
    if window.winfo_ismapped():apply()
    else:window.after(10,apply)

def dark_titlebars_everywhere(root):
    dark_titlebar(root)
    def mapped(event):
        w=event.widget
        if isinstance(w,tk.Toplevel) and not getattr(w,'_dark_titlebar',False):w._dark_titlebar=True;dark_titlebar(w)
    root.bind_class('Toplevel','<Map>',mapped,add='+')

# ---- navigation ----------------------------------------------------------------------------------

class NavItem(tk.Frame):
    """A Windows 11 Settings navigation row: icon, label, optional badge and an accent bar when selected."""
    def __init__(self,parent,text,command,image=None,glyph=None,badge='',menu=None,middle=None):
        root=parent.winfo_toplevel();super().__init__(parent,bg=PAGE,height=px(root,40));self.command=command;self.menu=menu;self.middle=middle;self.selected=False;self.hover=False
        self.pack_propagate(False)
        self.bar=tk.Frame(self,bg=ACCENT,width=max(2,px(root,3)),height=px(root,16))
        if image is not None:self.icon=tk.Label(self,image=image,bg=PAGE,bd=0)
        else:self.icon=tk.Label(self,text=glyph or '',font=font(root,'icons',12),fg=TEXT,bg=PAGE,width=2,bd=0)
        self.icon.pack(side='left',padx=(14,10))
        self.badge=tk.Label(self,text=badge,font=font(root,'text',9),fg=MUTED,bg=PAGE,bd=0);self.badge.pack(side='right',padx=(4,12))
        self.label=tk.Label(self,text=text,font=font(root,'text',10.5),fg=TEXT,bg=PAGE,anchor='w',bd=0);self.label.pack(side='left',fill='x',expand=True)
        for w in (self,self.icon,self.label,self.badge,self.bar):
            w.bind('<Enter>',lambda e:self.set_hover(True));w.bind('<Leave>',self.leave);w.bind('<ButtonRelease-1>',self.click)
            w.bind('<Button-3>',lambda e:self.menu and self.menu(e));w.bind('<Button-2>',lambda e:self.middle and self.middle())
    def leave(self,event):
        x,y=self.winfo_pointerxy();w=self.winfo_containing(x,y)
        if w not in (self,self.icon,self.label,self.badge,self.bar):self.set_hover(False)
    def click(self,event):
        x,y=self.winfo_pointerxy()
        if self.winfo_containing(x,y) in (self,self.icon,self.label,self.badge,self.bar):self.command()
    def set_hover(self,value):self.hover=value;self.paint()
    def set_selected(self,value):
        if value!=self.selected:self.selected=value;self.paint()
    def paint(self):
        bg=NAV_SELECTED if self.selected else NAV_HOVER if self.hover else PAGE
        for w in (self,self.icon,self.label,self.badge):
            if w.cget('bg')!=bg:w.configure(bg=bg)
        if self.selected:self.bar.place(x=0,rely=.5,anchor='w')
        else:self.bar.place_forget()
    def set(self,text=None,image=None,badge=None,badge_color=None):
        if text is not None and self.label.cget('text')!=text:self.label.configure(text=text)
        if image is not None and str(self.icon.cget('image'))!=str(image):self.icon.configure(image=image)
        if badge is not None and self.badge.cget('text')!=badge:self.badge.configure(text=badge)
        if badge_color and self.badge.cget('fg')!=badge_color:self.badge.configure(fg=badge_color)

class Sidebar(ttk.Frame):
    """Left navigation like Windows 11 Settings: app title, devices, actions."""
    def __init__(self,parent,app):
        root=parent.winfo_toplevel();super().__init__(parent,padding=(8,12,8,10),width=px(root,280));self.app=app;self.signature=None;self.buttons={};self.big_icons={}
        self.pack_propagate(False)
        title=ttk.Frame(self);title.pack(fill='x',padx=10,pady=(6,18))
        ttk.Label(title,image=app.file_icons['brand']).pack(side='left');t=ttk.Frame(title);t.pack(side='left',padx=(10,0))
        ttk.Label(t,text='LANward',style='AppTitle.TLabel').pack(anchor='w');ttk.Label(t,text=getattr(app,'author',''),style='NavGroup.TLabel').pack(anchor='w')
        ttk.Label(self,text='Devices',style='NavGroup.TLabel').pack(anchor='w',padx=14,pady=(0,4))
        self.list=ttk.Frame(self);self.list.pack(fill='x')
        self.add_item=NavItem(self,'Add device',app.new,glyph=GLYPH['add']);self.add_item.pack(fill='x',pady=(2,0))
        ttk.Frame(self).pack(fill='both',expand=True)
        self.update_item=NavItem(self,'',app.open_update,glyph=GLYPH['download'])  # shown only when a newer release exists
        self.update_item.label.configure(fg=ACCENT);self.update_item.icon.configure(fg=ACCENT)
        self.find_item=NavItem(self,'Find devices',app.discover,glyph=GLYPH['search']);self.find_item.pack(fill='x')
        self.more_item=NavItem(self,'Settings',lambda:app.show_settings(),glyph=GLYPH['settings']);self.more_item.pack(fill='x')
    def show_update(self,text):
        if text:
            self.update_item.label.configure(text=text)
            if not self.update_item.winfo_manager():self.update_item.pack(fill='x',before=self.find_item)
        elif self.update_item.winfo_manager():self.update_item.pack_forget()
    def icon_for(self,device):return device_icon(self,device or 'Other',22,PAGE)
    def render(self):
        app=self.app;active=app.active();sig=(app.settings_open(),)+tuple((str(s),s.profile['name'],s.profile.get('device'),s.profile.get('pinned'),s.connected,s.busy,getattr(s,'reachable',None),s is active) for s in app.sessions)
        if sig==self.signature:return
        self.signature=sig;structure=tuple(app.sessions)
        if structure!=getattr(self,'structure',None):
            self.structure=structure
            for w in self.list.winfo_children():w.destroy()
            self.buttons={}
            for s in app.sessions:
                item=NavItem(self.list,s.profile['name'],lambda s=s:app.select_tab(s),image=self.icon_for(s.profile.get('device')),menu=lambda e,s=s:app.menu_for(s,e),middle=lambda s=s:app.close(s))
                item.pack(fill='x',pady=(0,2));self.buttons[s]=item
        for s in app.sessions:
            name=s.profile['name'];name=name if len(name)<=24 else name[:22]+'…'
            # accent: working · green: connected or reachable · grey: not found on the network
            reach=getattr(s,'reachable',None)
            badge,color=('●',ACCENT) if s.busy else ('●',SUCCESS) if s.connected or reach else ('●','#6b6b6b') if reach is False else ('',MUTED)
            item=self.buttons[s];item.set(text=name,image=self.icon_for(s.profile.get('device')),badge=badge,badge_color=color)
            item.set_selected(s is active)
        self.more_item.set_selected(app.settings_open())

TabStrip=Sidebar


class Tooltip:
    """A small flyout that follows the pointer, used for file details."""
    def __init__(self, widget):
        self.widget = widget; self.top = None; self.label = None
    def show(self, text, x, y):
        if self.top is None:
            self.top = tk.Toplevel(self.widget); self.top.withdraw(); self.top.overrideredirect(True)
            try: self.top.attributes('-topmost', True)
            except tk.TclError: pass
            frame = tk.Frame(self.top, bg=LINE, bd=0); frame.pack()
            self.label = tk.Label(frame, bg=FLYOUT, fg=TEXT, justify='left', anchor='w', font=f(), padx=round(10 * DPI), pady=round(7 * DPI), wraplength=round(420 * DPI))
            self.label.pack(padx=1, pady=1)
        self.label.configure(text=text); self.top.update_idletasks()
        w, h = self.top.winfo_reqwidth(), self.top.winfo_reqheight()
        sw, sh = self.widget.winfo_screenwidth(), self.widget.winfo_screenheight()
        x = min(x + round(14 * DPI), sw - w - 4); y = y + round(20 * DPI)
        if y + h > sh - 4: y = y - h - round(28 * DPI)
        self.top.geometry(f'+{x}+{y}'); self.top.deiconify(); self.top.lift()
    def hide(self, event=None):
        if self.top is not None and self.top.winfo_viewable(): self.top.withdraw()

