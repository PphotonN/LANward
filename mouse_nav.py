"""Native Windows XBUTTON support for Tk builds that ignore mouse buttons 4/5.
The thread-local hook observes only the app's main window and never calls Tk
from the native callback. Linux/X11 uses Tk's generic ButtonPress instead.
"""
import os
from collections import deque

class MouseNavigation:
    def __init__(self, root):
        self.events=deque();self.hook=None;self.error=None
        if os.name!='nt':return
        import ctypes as c
        from ctypes import wintypes as w
        u=c.WinDLL('user32',use_last_error=True);k=c.WinDLL('kernel32',use_last_error=True)
        result=c.c_ssize_t
        proc=c.WINFUNCTYPE(result,c.c_int,w.WPARAM,w.LPARAM)
        u.GetAncestor.argtypes=(w.HWND,w.UINT);u.GetAncestor.restype=w.HWND
        u.SetWindowsHookExW.argtypes=(c.c_int,proc,w.HINSTANCE,w.DWORD);u.SetWindowsHookExW.restype=w.HANDLE
        u.CallNextHookEx.argtypes=(w.HANDLE,c.c_int,w.WPARAM,w.LPARAM);u.CallNextHookEx.restype=result
        u.UnhookWindowsHookEx.argtypes=(w.HANDLE,);u.UnhookWindowsHookEx.restype=w.BOOL
        k.GetCurrentThreadId.restype=w.DWORD
        root.update_idletasks();main=u.GetAncestor(root.winfo_id(),2)
        self.u=u
        @proc
        def hook(code,remove,lparam):
            try:
                if code>=0 and remove==1 and lparam:
                    m=c.cast(lparam,c.POINTER(w.MSG)).contents
                    if m.message in (0x020B,0x020C,0x020D) and u.GetAncestor(m.hWnd,2)==main:
                        button=(m.wParam>>16)&0xffff
                        if button in (1,2):
                            if m.message==0x020B:self.events.append((-1 if button==1 else 1,m.pt.x,m.pt.y))
                            m.message=0 # consume native mouse message; do not also navigate via driver default
            except Exception:pass
            return u.CallNextHookEx(None,code,remove,lparam)
        self.callback=hook # retain callback for lifetime of hook
        self.hook=u.SetWindowsHookExW(3,hook,None,k.GetCurrentThreadId())
        if not self.hook:self.error=f'Windows mouse navigation hook unavailable: {c.get_last_error()}'
        root.bind('<Destroy>',lambda e:self.close() if e.widget==root else None,add='+')
    def close(self):
        if self.hook:
            self.u.UnhookWindowsHookEx(self.hook);self.hook=None
