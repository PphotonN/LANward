"""File-manager drop events with live target hints via TkDND.
Windows WM_DROPFILES remains a drop-only fallback if TkDND cannot load.
No network work runs inside drag callbacks.
"""
from collections import deque
from pathlib import Path
import os
import stat
from backend import Entry, remote_join


def upload_groups(paths):
    """Group absolute filesystem paths by parent for the existing transfer queue."""
    groups = {}
    seen = set()
    errors = []
    for raw in paths:
        try:
            p = Path(raw)
            if not p.is_absolute() or not p.name:
                raise ValueError('Choose a file or folder, not a drive root')
            key = os.path.normcase(os.path.normpath(str(p)))
            if key in seen:
                continue
            seen.add(key)
            remote_join('/', p.name)
            st = p.lstat()
            if p.is_symlink() or getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400):
                raise ValueError('Symbolic links and reparse points are not followed')
            if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
                raise ValueError('Not a regular file or folder')
            groups.setdefault(p.parent, []).append(Entry(p.name, stat.S_ISDIR(st.st_mode), st.st_size))
        except (OSError, ValueError, TypeError) as exc:
            errors.append(f'{raw}: {exc}')
    return list(groups.items()), errors


class ExternalDrop:
    def __init__(self, root):
        self.events = deque()
        self.targets = {}
        self.active = None
        self.error = None
        self.supported = False
        self.root = root
        self.mode = None
        self.hover_session = None
        self.leave_after = None
        try:
            from tkinterdnd2 import TkinterDnD
            TkinterDnD._require(root)
            self.mode = 'tkdnd'
            self.supported = True
            root.bind('<Destroy>', lambda e: self.close() if e.widget == root else None, add='+')
            return
        except Exception as exc:
            self.error = f'TkDND unavailable; external hover is disabled: {exc}'
        if os.name != 'nt':
            return
        try:
            self._init_windows(root)
        except Exception as exc:
            self.error = f'Explorer drag and drop unavailable: {exc}'

    def _init_windows(self, root):
        import ctypes as c
        from ctypes import wintypes as w
        self.u = u = c.WinDLL('user32', use_last_error=True)
        self.shell = shell = c.WinDLL('shell32', use_last_error=True)
        self.cc = cc = c.WinDLL('comctl32', use_last_error=True)
        ptr = c.c_size_t
        result = c.c_ssize_t
        proc = c.WINFUNCTYPE(result, w.HWND, w.UINT, w.WPARAM, w.LPARAM, ptr, ptr)
        cc.SetWindowSubclass.argtypes = (w.HWND, proc, ptr, ptr)
        cc.SetWindowSubclass.restype = w.BOOL
        cc.RemoveWindowSubclass.argtypes = (w.HWND, proc, ptr)
        cc.RemoveWindowSubclass.restype = w.BOOL
        cc.DefSubclassProc.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        cc.DefSubclassProc.restype = result
        u.GetAncestor.argtypes = (w.HWND, w.UINT)
        u.GetAncestor.restype = w.HWND
        u.ClientToScreen.argtypes = (w.HWND, c.POINTER(w.POINT))
        u.ClientToScreen.restype = w.BOOL
        shell.DragAcceptFiles.argtypes = (w.HWND, w.BOOL)
        shell.DragAcceptFiles.restype = None
        shell.DragQueryFileW.argtypes = (w.HANDLE, w.UINT, w.LPWSTR, w.UINT)
        shell.DragQueryFileW.restype = w.UINT
        shell.DragQueryPoint.argtypes = (w.HANDLE, c.POINTER(w.POINT))
        shell.DragQueryPoint.restype = w.BOOL
        shell.DragFinish.argtypes = (w.HANDLE,)
        shell.DragFinish.restype = None

        @proc
        def callback(hwnd, msg, wp, lp, sid, ref):
            if msg == 0x0233:  # WM_DROPFILES
                try:
                    point = w.POINT()
                    # False means a non-client drop; never treat it as a file-pane drop.
                    if not shell.DragQueryPoint(wp, c.byref(point)) or not u.ClientToScreen(hwnd, c.byref(point)):
                        return 0
                    paths = []
                    for i in range(shell.DragQueryFileW(wp, 0xffffffff, None, 0)):
                        n = shell.DragQueryFileW(wp, i, None, 0)
                        if n:
                            buf = c.create_unicode_buffer(n + 1)
                            if shell.DragQueryFileW(wp, i, buf, n + 1) == n:
                                paths.append(buf.value)
                    session = self.targets.get(hwnd) or self.active
                    if session and paths:
                        self.events.append((session, session.remote.current, point.x, point.y, paths))
                except Exception as exc:
                    self.error = f'Explorer drop failed: {exc}'
                finally:
                    shell.DragFinish(wp)
                return 0
            if msg == 0x0082:  # WM_NCDESTROY
                self.targets.pop(hwnd, None)
                cc.RemoveWindowSubclass(hwnd, callback, sid)
            return cc.DefSubclassProc(hwnd, msg, wp, lp)

        self.callback = callback  # strong reference while native windows exist
        root.update_idletasks()
        hwnd = u.GetAncestor(root.winfo_id(), 2) or root.winfo_id()
        self._register(hwnd, None)
        self.mode = 'wm_dropfiles'
        self.supported = True
        root.bind('<Destroy>', lambda e: self.close() if e.widget == root else None, add='+')

    def _register(self, hwnd, session):
        if hwnd in self.targets:
            return
        if not self.cc.SetWindowSubclass(hwnd, self.callback, 1, 0):
            raise OSError(f'SetWindowSubclass failed for {hwnd}')
        self.targets[hwnd] = session
        self.shell.DragAcceptFiles(hwnd, True)

    def set_active(self, session):
        if session is not self.active:
            self.clear_hover()
            self.active = session

    def clear_hover(self):
        if self.leave_after is not None:
            try: self.root.after_cancel(self.leave_after)
            except Exception: pass
            self.leave_after = None
        old, self.hover_session = self.hover_session, None
        if old is not None and not old.closed:
            old.remote.clear_drop()

    def valid_target(self, session, x, y):
        return (session is self.active and not session.closed and
                not self.root.grab_current() and session.remote.contains_point(x,y) and
                session.drop_ready(session.remote))

    def hover(self, session, event):
        if self.leave_after is not None:
            self.root.after_cancel(self.leave_after);self.leave_after=None
        x,y=event.x_root,event.y_root
        if not self.valid_target(session,x,y):
            self.clear_hover();return 'refuse_drop'
        if self.hover_session is not session:self.clear_hover()
        self.hover_session=session
        session.remote.show_drop(x,y,'Upload')
        return 'copy'

    def leave(self, session, event=None):
        if self.hover_session is session and self.leave_after is None:
            # Enter/leave may occur between children of the same pane.
            self.leave_after=self.root.after(30,self.clear_hover)

    def drop(self, session, event):
        try:
            x,y=event.x_root,event.y_root
            if not self.valid_target(session,x,y):return 'refuse_drop'
            paths=list(self.root.tk.splitlist(event.data))
            if not paths:return 'refuse_drop'
            self.events.append((session,session.remote.current,x,y,paths,session.remote.drop_destination(x,y)))
            return 'copy'
        except Exception as exc:
            self.error=f'File drop failed: {exc}';return 'refuse_drop'
        finally:self.clear_hover()

    def register_pane(self, session):
        if not self.supported:
            return
        if self.mode=='tkdnd':
            # Register the panel and its file list. Child windows without a
            # target inherit the enclosing drop target via TkDND.
            widgets=[session.remote,session.remote.tree]
            if hasattr(session.remote,'placeholder'):widgets.append(session.remote.placeholder)
            for widget in widgets:
                try:
                    widget.drop_target_register('DND_Files')
                    widget.dnd_bind('<<DropEnter>>',lambda e,s=session:self.hover(s,e))
                    widget.dnd_bind('<<DropPosition>>',lambda e,s=session:self.hover(s,e))
                    widget.dnd_bind('<<DropLeave>>',lambda e,s=session:self.leave(s,e))
                    widget.dnd_bind('<<Drop>>',lambda e,s=session:self.drop(s,e))
                except Exception as exc:self.error=f'Could not register drag target: {exc}'
            return
        # Register the native windows inside the panel too, for Shell versions
        # that choose the child HWND under the pointer instead of its top level.
        widgets = [session.remote]
        while widgets:
            widget = widgets.pop()
            widgets.extend(widget.winfo_children())
            try:
                self._register(widget.winfo_id(), session)
            except Exception as exc:
                self.error = f'Could not register a drop target: {exc}'

    def close(self):
        if self.leave_after is not None:
            try:self.root.after_cancel(self.leave_after)
            except Exception:pass
            self.leave_after=None
        self.hover_session=None
        if self.mode=='tkdnd':
            self.events.clear();self.supported=False;return
        for hwnd in list(self.targets):
            self.shell.DragAcceptFiles(hwnd, False)
            self.cc.RemoveWindowSubclass(hwnd, self.callback, 1)
        self.targets.clear()
        self.events.clear()
        self.supported = False
