import os as _os; _os.environ.setdefault('LANWARD_LANG','en'); _os.environ['LANWARD_NO_UPDATE_CHECK']='1'  # tests never go online
"""GUI integration tests; run with a display (or xvfb-run on Linux)."""
import os, re, tempfile, unittest, tkinter as tk, time, socketserver, threading, gc
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import localftp as ui
from tests import Handler
from backend import Entry

# Keep every test window invisible and off-screen so test runs never flash on the desktop.
_toplevel_init=tk.Toplevel.__init__
def _hidden_toplevel(self,*a,**k):
    _toplevel_init(self,*a,**k)
    try:self.attributes('-alpha',0.0)
    except tk.TclError:pass
tk.Toplevel.__init__=_hidden_toplevel
def hidden_root():
    root=tk.Tk();root.attributes('-alpha',0.0);root.geometry('+-6000+-6000');return root

class GUI(unittest.TestCase):
    def setUp(self):
        # Tk objects must be collected on the UI thread, not FTP worker threads.
        gc.collect();self.gc_enabled=gc.isenabled();gc.disable()
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.old=ui.STATE;ui.STATE=self.base/'workspace.json';self.root=hidden_root();self.app=ui.App(self.root);self.root.attributes('-alpha',0.0);self.root.geometry('+-6000+-6000');self.root.update()
        # A modal that a test did not expect must fail fast instead of waiting on screen.
        def unexpected(*a,**k):raise AssertionError(f'Unexpected dialog: {a[1:3]}')
        self.guard=patch.object(ui,'ask_choice',side_effect=unexpected);self.guard.start()
    def tearDown(self):
        self.guard.stop()
        for s in self.app.sessions:
            s.cancel_retry()
            if s.adapter:s.adapter.close()
        self.root.after_cancel(self.app.poll_id);self.root.destroy();ui.STATE=self.old;self.tmp.cleanup()
        self.app=None;self.root=None;s=None;gc.collect()
        if self.gc_enabled:gc.enable()
    def pump(self,predicate,timeout=8):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            self.root.update()
            if predicate():return
            time.sleep(.02)
        self.fail('GUI operation timed out')
    def test_idle_loss_reconnect_and_manual_disconnect(self):
        remote=self.base/'server';remote.mkdir();(remote/'folder').mkdir()
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            p=ui.default_profile('Idle console');p.update(host='127.0.0.1',port=server.server_address[1],remote='/folder',timeout=1)
            s=self.app.add(p,'');s.toggle()
            try:
                self.pump(lambda:s.connected and not s.busy and s.remote.current=='/folder')
                # A console may not implement NOOP; PWD fallback must not reconnect.
                server.reject_noop=True;s.last_activity-=60
                self.pump(lambda:s.last_activity>time.monotonic()-3 and not s.busy)
                self.assertEqual(server.connections,1)
                # Real EOF on idle control connection, then automatic recovery.
                server.reject_noop=False;server.drop_noop=True;s.adapter.retries=0;s.last_activity-=60
                self.pump(lambda:not s.connected and s.retry_after is not None)
                self.assertEqual(s.connect_btn.cget('text'),'Cancel reconnect')
                self.pump(lambda:s.connected and not s.busy and server.connections==2)
                self.assertEqual(s.remote.current,'/folder');self.assertFalse(s.queue_paused)
                # Cancel a pending reconnect; no new server connection may occur.
                server.drop_noop=True;s.adapter.retries=0;s.last_activity-=60
                self.pump(lambda:not s.connected and s.retry_after is not None)
                s.toggle();self.assertIsNone(s.retry_after);self.assertFalse(s.want_connection)
                until=time.monotonic()+2.2
                while time.monotonic()<until:self.root.update();time.sleep(.02)
                self.assertEqual(server.connections,2);self.assertEqual(s.connect_btn.cget('text'),'Connect')
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();thread.join()
    def test_transfer_loss_queue_recovers(self):
        src=self.base/'src';src.mkdir();remote=self.base/'server';remote.mkdir()
        (src/'first.bin').write_bytes(os.urandom(700000));(src/'next.bin').write_bytes(b'next file')
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            p=ui.default_profile('Console');p.update(host='127.0.0.1',port=server.server_address[1],local=str(src),timeout=1)
            s=self.app.add(p,'');s.toggle()
            try:
                self.pump(lambda:s.connected and not s.busy);s.adapter.retries=0;server.drop_upload=True
                with patch.object(s,'show_errors'),patch.object(ui,'ask_overwrite',return_value=False):
                    s.transfer(False,[Entry('first.bin',False,700000)]);s.transfer(False,[Entry('next.bin',False,9)])
                    self.pump(lambda:not s.connected and s.retry_after is not None)
                    self.pump(lambda:s.connected and not s.busy and not s.pending and (remote/'next.bin').exists())
                self.assertEqual((remote/'next.bin').read_bytes(),b'next file');self.assertEqual(len(s.failed),1);self.assertFalse(s.queue_paused);self.assertEqual(s.batch.snapshot()['completed'],1)
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();thread.join()
    def test_fixed_scale_and_legacy_settings(self):
        from tkinter import ttk
        self.app.add(ui.default_profile('Console'),'');self.root.update();style=ttk.Style(self.root)
        self.assertEqual(self.root._ui_percent,85);self.assertEqual(int(style.lookup('Treeview','rowheight')),29)
        self.assertEqual(ui.load()['ui_scale'],85);self.assertTrue(ui.load()['fast_ui'])
        self.assertFalse(hasattr(self.app,'ui_scale'));self.assertFalse(hasattr(self.app,'fast_ui'))
        labels=[]
        def collect(w):
            if 'text' in w.keys():labels.append(str(w.cget('text')))
            for child in w.winfo_children():collect(child)
        collect(self.root)
        self.assertNotIn('Fast UI',labels);self.assertNotIn('UI %',labels);self.assertIn('Version '+ui.APP_VERSION,labels)
    def test_drag_feedback_and_navigation(self):
        s=self.app.add(ui.default_profile('Console'),'');s.set_connection_state(True)
        s.remote.show('/',[Entry('folder',True,0),Entry('rom.bin',False,10)])
        self.root.update();p=s.remote;t=p.tree
        self.assertTrue(p.nav_buttons[0].instate(['disabled']));self.assertTrue(p.nav_buttons[1].instate(['disabled']))
        self.assertTrue(p.nav_buttons[2].instate(['disabled']));self.assertTrue(p.nav_buttons[3].instate(['!disabled']))
        row=next(i for i,e in p.entries.items() if e.directory);x,y,w,h=t.bbox(row)
        event=SimpleNamespace(x_root=t.winfo_rootx()+x+8,y_root=t.winfo_rooty()+y+5)
        d=self.app.external_drop;d.set_active(s)
        self.assertEqual(d.hover(s,event),'copy');self.root.update()
        self.assertTrue(all(edge.winfo_ismapped() for edge in p.drop_edges));self.assertEqual(p._drop_row,row)
        self.assertEqual(p.tree.item(row,'tags'),('drop_target',));self.assertIn('folder',p.count.get())
        self.assertEqual(d.hover(s,event),'copy');self.assertEqual(p.drop_destination(event.x_root,event.y_root),'/folder')
        event.data='{'+str(self.base/'ROM з пробілами.bin')+'} {'+str(self.base/'second.bin')+'}'
        self.assertEqual(d.drop(s,event),'copy');self.root.update_idletasks()
        self.assertFalse(any(edge.winfo_ismapped() for edge in p.drop_edges));self.assertNotIn('drop_target',p.tree.item(row,'tags'))
        args=d.events.popleft();self.assertEqual(args[-1],'/folder');self.assertEqual(len(args[4]),2)
        self.assertEqual(d.hover(s,event),'copy');d.leave(s);self.pump(lambda:p._drop_key is None)
        self.assertEqual(d.hover(s,event),'copy');s.set_connection_state(False);self.assertIsNone(p._drop_key)
        self.assertEqual(d.hover(s,event),'refuse_drop');self.assertEqual(d.drop(s,event),'refuse_drop');self.assertFalse(d.events)
        s.set_connection_state(True);s.remote.show('/folder',[]);self.assertTrue(p.nav_buttons[0].instate(['!disabled']));self.assertTrue(p.nav_buttons[2].instate(['!disabled']))
        s.remote.show('/',[],('travel',0));self.assertTrue(p.nav_buttons[1].instate(['!disabled']))
    def test_internal_drag_feedback(self):
        s=self.app.add(ui.default_profile('Console'),'');s.set_connection_state(True);s.remote.show('/',[]);self.root.update()
        source=s.local;target=s.remote
        source.drag=(0,0,'0',[Entry('rom.bin',False,10)])
        e=SimpleNamespace(x_root=target.winfo_rootx()+20,y_root=target.winfo_rooty()+20)
        source.drag_motion(e);self.root.update_idletasks();self.assertTrue(all(edge.winfo_ismapped() for edge in target.drop_edges))
        source.cancel_drag();self.assertIsNone(target._drop_key);self.assertIsNone(source.drag)
        source.drag=(0,0,'0',[Entry('rom.bin',False,10)]);source.drag_motion(e)
        with patch.object(s,'transfer') as transfer:
            source.drag_end(e);transfer.assert_called_once();self.assertFalse(transfer.call_args.kwargs['ask']);self.assertIsNone(target._drop_key)
    def test_incremental_list_sort_and_refresh(self):
        s=self.app.add(ui.default_profile('Large listing'),'');p=s.remote
        entries=[Entry(f'file{i:05}.bin',False,i) for i in range(10000)]
        p.show('/',entries);ids=tuple(p.tree.get_children());p.tree.selection_set(ids[10]);p.tree.focus(ids[10]);p.tree.yview_moveto(.5)
        with patch.object(p.tree,'insert',wraps=p.tree.insert) as insert,patch.object(p.tree,'delete',wraps=p.tree.delete) as delete:
            p.show('/',entries,False);self.assertEqual(insert.call_count,0);self.assertEqual(delete.call_count,0)
        self.assertEqual(p.tree.get_children(),ids);self.assertEqual(p.tree.selection(),(ids[10],));self.assertEqual(p.tree.focus(),ids[10])
        p.sort('size');p.sort('size');self.assertEqual(p.tree.get_children(),tuple(reversed(ids)))
        changed=entries[1:]+[Entry('new.bin',False,5)];p.show('/',changed,False)
        self.assertNotIn(ids[0],p.entries);self.assertEqual(len(p.entries),10000);self.assertEqual(p.entries[ids[10]].name,entries[10].name)
    def test_idle_and_tab_reuse(self):
        a=self.app.add(ui.default_profile('A'),'');b=self.app.add(ui.default_profile('B'),'');self.root.update()
        tabs=dict(self.app.tabs.buttons)
        a.set_connection_state(True);self.app.refresh_tabs();self.assertEqual(tabs,self.app.tabs.buttons)
        self.app.select_tab(a);self.root.update();self.assertEqual(tabs,self.app.tabs.buttons)
        with patch.object(a,'render_stats',wraps=a.render_stats) as ar,patch.object(b,'render_stats',wraps=b.render_stats) as br:
            for _ in range(100):self.app.poll_events()
            self.assertEqual(ar.call_count+br.call_count,0)
        self.assertTrue(a.connected)
    def test_simple_setup_helpers(self):
        self.assertEqual(ui.parse_address(' ftp://192.168.1.5:2121/dev_hdd0 '),('192.168.1.5',2121,'FTP'))
        self.assertEqual(ui.parse_address('10.0.0.7'),('10.0.0.7',None,None));self.assertEqual(ui.parse_address('sftp://deck@10.0.0.8'),('10.0.0.8',None,'SFTP'))
        with self.assertRaises(ValueError):ui.parse_address('10.0.0.7:abc')
        self.assertEqual(ui.guess_device('220 webMAN ftpd'),'PS3');self.assertEqual(ui.guess_device('220 ftpiiu everywhere'),'Wii U');self.assertEqual(ui.guess_device('SSH-2.0-OpenSSH','SFTP'),'Linux');self.assertIsNone(ui.guess_device('220 Welcome'))
        self.assertTrue(all(name in ui.DEVICE_PRESETS for name in ui.DEVICE_ICONS))
    def test_profile_dialog_presets_and_submit(self):
        d=ui.ProfileDialog(self.app,ui.default_profile(),'');self.root.update()
        self.assertEqual(d.vars['name'].get(),'');self.assertFalse(d.advanced.winfo_ismapped());self.assertFalse(d.login.winfo_ismapped())
        self.root.update();sizes=set()
        for name in list(ui.DEVICE_PRESETS)+['PS3']:  # hints of every length, login fields for Xbox / Steam Deck / Linux
            d.vars['device'].set(name);d.device_changed();self.root.update();sizes.add((d.winfo_width(),d.winfo_height()))
            self.assertLessEqual((d.winfo_reqwidth(),d.winfo_reqheight()),(d.winfo_width(),d.winfo_height()))  # nothing cut off
        d.toggle_advanced();self.root.update();sizes.add((d.winfo_width(),d.winfo_height()));d.toggle_advanced();self.root.update()
        self.assertEqual(len(sizes),1,sizes)  # the window never changes size
        d.vars['device'].set('PS4');d.device_changed();self.assertEqual(d.vars['port'].get(),'2121')
        d.vars['port'].set('9999');d.vars['device'].set('Switch');d.device_changed();self.assertEqual(d.vars['port'].get(),'9999')
        d.vars['device'].set('Steam Deck');d.device_changed();self.root.update();self.assertEqual(d.vars['protocol'].get(),'SFTP');self.assertEqual(d.vars['username'].get(),'deck');self.assertTrue(d.login.winfo_ismapped())
        d.vars['host'].set('');d.submit();self.assertIn('IP address',d.error.get());self.assertIsNone(d.result)
        d.vars['host'].set('192.168.1.9:2222');d.submit();p,password=d.result
        self.assertEqual((p['host'],p['port'],p['name'],p['protocol']),('192.168.1.9',2222,'Steam Deck','SFTP'))
    def test_long_names_keep_extension(self):
        pane=self.app.add(ui.default_profile('PS3'),'').local
        pane._name_avail=pane.text_width('Teenage Mutant Ninja')
        short=pane.short_name('Teenage Mutant Ninja Turtles Arcade Attack (USA).nds')
        self.assertTrue(short.endswith('(USA).nds'),short);self.assertIn('…',short);self.assertLessEqual(pane.text_width(short),pane._name_avail)
        self.assertEqual(pane.short_name('a.txt'),'a.txt')
        e=ui.Entry('Game (USA).nds',False,64*1024*1024,'2026-12-20 17:50')
        self.assertIn('Game (USA).nds',pane.details(e));self.assertIn('2026-12-20 17:50',pane.details(e))
    def test_update_check(self):
        def run(result):
            with patch.object(ui,'latest_release',side_effect=result if isinstance(result,Exception) else None,return_value=None if isinstance(result,Exception) else result):
                self.app.check_for_update(True);deadline=time.time()+5
                while getattr(self.app,'_update_checking',False) and time.time()<deadline:self.root.update();time.sleep(.02)
                self.root.update()
        self.app.show_settings();self.root.update()
        run(('0.0.1','https://example.invalid/old'))
        self.assertIsNone(self.app.update_info);self.assertEqual(self.app.update_status.get(),'You have the latest version');self.assertFalse(self.app.tabs.update_item.winfo_manager())
        run(OSError('offline'))
        self.assertEqual(self.app.update_status.get(),'Could not check for updates')
        run(('99.0.0','https://example.invalid/new'))
        self.assertEqual(self.app.update_info,('99.0.0','https://example.invalid/new'))
        self.assertTrue(self.app.tabs.update_item.winfo_manager());self.assertEqual(self.app.update_button.cget('text'),'Download')
        self.assertEqual(ui.version_tuple('v0.16.1'),(0,16,1));self.assertGreater(ui.version_tuple('0.17.0'),ui.version_tuple('0.16.10'[:6]))
        self.app.check_updates.set(False);self.app.persist();self.assertFalse(ui.load().get('check_updates'))
    def test_window_position(self):
        app,root=self.app,self.root
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        def geo():
            root.update_idletasks();m=re.match(r'^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$',root.tk.call('wm','geometry',root._w));return tuple(map(int,m.groups()))
        app.place_window(dict(x=120,y=90,w=900,h=600,zoomed=False))
        self.assertEqual(geo(),(900,600,120,90))  # same place as last time
        app.place_window(dict(x=-40000,y=90,w=900,h=600))  # that monitor is gone
        w,h,x,y=geo();self.assertTrue(abs(x+w/2-sw/2)<=2 and 0<=y<sh/2,(w,h,x,y,sw,sh))  # centred instead
        app.place_window(None);w,h,x,y=geo();self.assertTrue(abs(x+w/2-sw/2)<=2)
        app.place_window(dict(x=200,y=150,w=1000,h=700));geo();app.remember_geometry()
        self.assertEqual({k:app.window_state()[k] for k in 'xywh'},dict(x=200,y=150,w=1000,h=700))
    def test_reachability_probe(self):
        import socket
        server=socket.socket();server.bind(('127.0.0.1',0));server.listen(4);port=server.getsockname()[1]
        closed=socket.socket();closed.bind(('127.0.0.1',0));dead=closed.getsockname()[1];closed.close()
        try:
            p=ui.default_profile('Up');p.update(host='127.0.0.1',port=port);a=self.app.add(p,'')
            q=ui.default_profile('Down');q.update(host='127.0.0.1',port=dead);b=self.app.add(q,'')
            calls=[]
            for x in (a,b):x.connect_session=lambda x=x:calls.append(x)
            with patch.object(self.app,'app_focused',return_value=True):
                self.app.probe();deadline=time.time()+8
                while (a.reachable is None or b.reachable is None) and time.time()<deadline:self.root.update();time.sleep(.05)
            self.assertTrue(a.reachable);self.assertFalse(b.reachable)
            self.assertEqual(calls,[a])  # a device that shows up connects by itself
            a.reachable=None;a.user_offline=True;self.assertFalse(a.auto_connect())  # but not after the user disconnected it
            a.user_offline=False;self.assertFalse(a.auto_connect())  # nor again within a minute
            self.assertEqual(a.remote._placeholder_sig[0],'Device is available');self.assertEqual(a.status.get(),'Available on the network');self.assertEqual(b.status.get(),'Not found on the network')
        finally:server.close()
    def test_remote_placeholder_states(self):
        s=self.app.add(ui.default_profile('Empty'),'');self.root.update()
        self.assertEqual(s.remote._placeholder_sig[0],'Device is not set up')
        s.profile['host']='10.0.0.2';s.update_controls();self.assertEqual(s.remote._placeholder_sig[0],'Not connected')
        s.connect_error='[WinError 10061] refused';s.update_controls();self.assertEqual(s.remote._placeholder_sig[0],'Could not connect')
        s.set_connection_state(True);s.remote.show('/',[],False);self.assertEqual(s.remote._placeholder_sig[0],'This folder is empty')
        s.remote.show('/',[Entry('a.bin',False,1)],False);self.assertIsNone(s.remote._placeholder_sig)
        with patch.object(ui.messagebox,'showinfo') as info:s.set_connection_state(False);s.transfer(False);info.assert_called_once()
    def test_lanward_brand_and_legacy_storage(self):
        self.assertEqual(self.root.title(),'LANward '+ui.APP_VERSION)
        self.assertEqual(ui.CONFIG.name,'LocalFTP')
        self.assertEqual(ui.KEYRING_SERVICE,'LocalFTP')
        self.assertEqual(self.app.file_icons['brand_large'].width(),64)
        p=ui.default_profile('Old console');p['remember']=True
        with patch.dict('sys.modules',{'keyring':SimpleNamespace(get_password=lambda service,pid: 'saved' if service=='LocalFTP' and pid==p['id'] else '')}):
            self.assertEqual(self.app.get_password(p),'saved')
    def test_pin_persist_and_drag(self):
        a=self.app.add(ui.default_profile('PS3'),'');b=self.app.add(ui.default_profile('Switch'),'');self.app.pin(b);self.root.update();self.assertEqual(self.app.sessions,[b,a]);self.assertTrue(ui.load()['profiles'][0]['pinned']);import fluent_icons;self.assertTrue(set(ui.DEVICE_ICONS)<=set(fluent_icons.DEVICES));self.app.notebook.select(b);self.root.update()
        # Simulate the release of an actual internal drag over the other panel.
        b.set_connection_state(True);b.remote.show('/',[]);self.root.update();b.local.drag=(0,0,'0',[Entry('a.bin',False,5)])
        with patch.object(b,'transfer') as transfer:
            b.local.drag_end(SimpleNamespace(x_root=b.remote.winfo_rootx()+5,y_root=b.remote.winfo_rooty()+5));transfer.assert_called_once();self.assertFalse(transfer.call_args.args[0]);self.assertEqual(transfer.call_args.kwargs['items'][0].name,'a.bin')
    def test_queue_real_ftp(self):
        src=self.base/'source';src.mkdir();remote=self.base/'server';remote.mkdir();(src/'one.bin').write_bytes(os.urandom(90000));(src/'two.bin').write_bytes(os.urandom(100000))
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            p=ui.default_profile('Console');p.update(host='127.0.0.1',port=server.server_address[1],local=str(src),timeout=3);s=self.app.add(p,'');s.toggle()
            try:
                self.pump(lambda:s.connected and not s.busy and bool(s.remote.current))
                with patch.object(ui,'ask_overwrite',return_value=False):
                    s.transfer(False,[Entry('one.bin',False,90000)]);s.transfer(False,[Entry('two.bin',False,100000)])
                    self.assertEqual(len(s.pending),1)
                self.pump(lambda:not s.busy and not s.pending);self.assertEqual(s.failed,[]);self.assertEqual((src/'one.bin').read_bytes(),(remote/'one.bin').read_bytes());self.assertEqual((src/'two.bin').read_bytes(),(remote/'two.bin').read_bytes());self.assertEqual(s.progress.get(),100);self.assertEqual(s.batch.snapshot()['completed'],2);self.assertEqual(s.overall.get(),100)
                (remote/'target').mkdir();s.remote.go('/',False);self.pump(lambda:not s.busy)
                s.remote.tree.selection_set(next(i for i,e in s.remote.entries.items() if e.name=='one.bin'));s.cut_remote();s.remote.go('/target');self.pump(lambda:not s.busy)
                with patch.object(ui.messagebox,'askyesno',return_value=True):s.paste_remote()
                self.pump(lambda:not s.busy);self.assertIsNone(s.remote_clipboard);self.assertEqual((remote/'target'/'one.bin').read_bytes(),(src/'one.bin').read_bytes());self.assertFalse((remote/'one.bin').exists());self.assertIn('one.bin',[e.name for e in s.remote.entries.values()])
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();thread.join()
    def test_hotkeys_partial_move_and_download(self):
        remote=self.base/'server';remote.mkdir();out=self.base/'out';out.mkdir();(remote/'from').mkdir();(remote/'to').mkdir()
        for name in ('a.bin','b.bin','c.bin'):(remote/'from'/name).write_bytes(name.encode()*1000)
        (remote/'to'/'b.bin').write_bytes(b'keep');(out/'b.bin').write_bytes(b'local keep')
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            p=ui.default_profile('Console');p.update(host='127.0.0.1',port=server.server_address[1],remote='/from',local=str(out),timeout=2);s=self.app.add(p,'');s.toggle()
            def key(tree,seq):
                tree.focus_force();self.root.update();tree.event_generate(seq);self.root.update()
            try:
                self.pump(lambda:s.connected and not s.busy and s.remote.current=='/from')
                key(s.remote.tree,'<Control-a>');self.assertEqual(len(s.remote.selected()),3)
                with patch.object(ui,'ask_overwrite',return_value=False),patch.object(s,'show_errors'):
                    s.transfer(True);self.pump(lambda:not s.busy)
                self.assertEqual((out/'a.bin').read_bytes(),(remote/'from'/'a.bin').read_bytes());self.assertEqual((out/'c.bin').read_bytes(),(remote/'from'/'c.bin').read_bytes());self.assertEqual((out/'b.bin').read_bytes(),b'local keep');self.assertEqual(s.batch.snapshot()['completed'],2);self.assertEqual(s.batch.snapshot()['failed_files'],1);self.assertEqual(len(s.failed),1);self.assertTrue(s.connected);self.assertEqual(server.connections,1)
                self.assertLess(s.overall.get(),100);self.assertIn('b.bin',s.last_errors[0]);self.assertEqual(server.mlsd_calls,1)
                key(s.remote.tree,'<Control-a>');key(s.remote.tree,'<Control-x>');self.assertEqual(len(s.clipboard[2]),3)
                s.remote.go('/to');self.pump(lambda:not s.busy)
                with patch.object(ui.messagebox,'askyesno',return_value=True),patch.object(s,'show_errors'):
                    key(s.remote.tree,'<Control-v>');self.pump(lambda:not s.busy)
                self.assertEqual(s.metrics['Completed'].get(),'2');self.assertEqual(s.metrics['Remaining'].get(),'1');self.assertEqual(len(s.clipboard[2]),1);self.assertEqual((remote/'to'/'b.bin').read_bytes(),b'keep');self.assertTrue((remote/'from'/'b.bin').exists());self.assertFalse((remote/'from'/'a.bin').exists());self.assertTrue((remote/'to'/'c.bin').exists());self.assertEqual(server.connections,1);self.assertTrue(s.connected)
                # Permanent CWD errors must not reconnect or reset the current view.
                with patch.object(s,'show_errors'):
                    s.remote.go('/missing');self.pump(lambda:not s.busy)
                self.assertTrue(s.connected);self.assertEqual(server.connections,1);self.assertEqual(s.remote.current,'/to')
                s.profile['keepalive']=False;s.last_activity-=120;self.root.update();time.sleep(.12);self.root.update();self.assertEqual(server.connections,1);self.assertFalse(s.busy)
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();th.join()
    def test_nested_download_retry_without_recopy(self):
        remote=self.base/'server';remote.mkdir();out=self.base/'out';out.mkdir();(remote/'folder'/'nested').mkdir(parents=True);(out/'folder').mkdir();(out/'folder'/'b.bin').write_bytes(b'original')
        (remote/'folder'/'a.bin').write_bytes(b'a'*150000);(remote/'folder'/'b.bin').write_bytes(b'b'*90000);(remote/'folder'/'nested'/'c.bin').write_bytes(b'c'*70000);(remote/'folder'/'empty').mkdir()
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            p=ui.default_profile('Console');p.update(host='127.0.0.1',port=server.server_address[1],local=str(out),timeout=2);s=self.app.add(p,'');s.toggle()
            try:
                self.pump(lambda:s.connected and not s.busy)
                with patch.object(ui,'ask_overwrite',return_value=False),patch.object(s,'show_errors'):
                    s.transfer(True,[e for e in s.remote.entries.values() if e.name=='folder']);self.pump(lambda:not s.busy)
                self.assertEqual(s.batch.snapshot()['total_files'],3);self.assertEqual(s.batch.snapshot()['completed'],2);self.assertTrue((out/'folder'/'empty').is_dir());self.assertEqual((out/'folder'/'nested'/'c.bin').read_bytes(),b'c'*70000)
                a=out/'folder'/'a.bin';stamp=a.stat().st_mtime_ns
                (out/'folder'/'b.bin').unlink();s.retry_job(s.failed[0],False);s.queue_paused=False;s.next_job();self.pump(lambda:not s.busy)
                self.assertFalse(s.failed);self.assertEqual(a.stat().st_mtime_ns,stamp);self.assertEqual((out/'folder'/'b.bin').read_bytes(),b'b'*90000);self.assertEqual(s.batch.snapshot()['total_files'],3);self.assertEqual(s.batch.snapshot()['completed'],3);self.assertEqual(s.overall.get(),100);self.assertEqual(server.connections,1)
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();th.join()
    def test_local_copy_and_cut_keys(self):
        src=self.base/'src';src.mkdir();dest=self.base/'dest';dest.mkdir();(src/'one.bin').write_bytes(b'one');(src/'two.bin').write_bytes(b'two')
        p=ui.default_profile('Local');p['local']=str(src);s=self.app.add(p,'');self.root.update();t=s.local.tree;t.focus_force();self.root.update();t.event_generate('<Control-a>');self.root.update();self.assertEqual(len(s.local.selected()),2);t.event_generate('<Control-c>');self.root.update();self.assertFalse(s.clipboard[3]);s.local.go(str(dest))
        with patch.object(ui.messagebox,'askyesno',return_value=True):
            t.event_generate('<Control-v>');self.pump(lambda:not s.busy)
        self.assertEqual((dest/'one.bin').read_bytes(),b'one');self.assertEqual((src/'two.bin').read_bytes(),b'two');self.assertEqual(s.metrics['Completed'].get(),'2')
    def test_mouse_history_both_panes(self):
        # Transparent test windows are skipped by Windows hit-testing; resolve the widget from pane geometry instead.
        def containing(x,y):
            for s in self.app.sessions:
                for pane in (s.local,s.remote):
                    t=pane.tree
                    if t.winfo_rootx()<=x<t.winfo_rootx()+t.winfo_width() and t.winfo_rooty()<=y<t.winfo_rooty()+t.winfo_height():return t
        self.root.winfo_containing=containing
        src=self.base/'src';src.mkdir();a=src/'a';b=src/'b';c=src/'c'
        for folder in (a,b,c):folder.mkdir()
        remote=self.base/'server';remote.mkdir();(remote/'one').mkdir();(remote/'two').mkdir()
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            p=ui.default_profile('Mouse');p.update(host='127.0.0.1',port=server.server_address[1],local=str(a),timeout=2);s=self.app.add(p,'');s.toggle()
            try:
                self.pump(lambda:s.connected and not s.busy)
                for folder in (b,a,c):s.local.go(str(folder))
                def mouse(pane,delta):
                    t=pane.tree;self.root.update();x=t.winfo_rootx()+20;y=t.winfo_rooty()+30
                    if os.name=='nt':
                        # Exercise the same queue used by the native Windows hook.
                        self.app.mouse_nav.events.append((delta,x,y));self.pump(lambda:not self.app.mouse_nav.events)
                    else:t.event_generate('<ButtonPress>',button=8 if delta<0 else 9,x=20,y=30,rootx=x,rooty=y);self.root.update()
                    self.pump(lambda:not s.busy)
                mouse(s.local,-1);self.assertEqual(s.local.current,str(a));self.assertEqual(s.local.index,2)
                mouse(s.local,-1);self.assertEqual(s.local.current,str(b));mouse(s.local,-1);self.assertEqual(s.local.current,str(a));self.assertEqual(s.local.index,0)
                mouse(s.local,1);self.assertEqual(s.local.current,str(b));mouse(s.local,1);self.assertEqual(s.local.index,2)
                s.remote.go('/one');self.pump(lambda:not s.busy);s.remote.go('/two');self.pump(lambda:not s.busy)
                mouse(s.remote,-1);self.assertEqual(s.remote.current,'/one');mouse(s.remote,1);self.assertEqual(s.remote.current,'/two');self.assertEqual(s.local.current,str(a))
                self.assertEqual(server.connections,1)
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();th.join()
    def test_explorer_drop_real_ftp(self):
        # Exercise the same handoff as native Windows WM_DROPFILES with real FTP.
        src=self.base/'source';other=self.base/'another';local=self.base/'local';remote=self.base/'server'
        for d in (src,other,local,remote):d.mkdir()
        (src/'ROM з пробілами.wsc').write_bytes(b'rom'*40000)
        (src/'pack'/'nested').mkdir(parents=True);(src/'pack'/'empty').mkdir()
        (src/'pack'/'nested'/'game.bin').write_bytes(b'game'*30000)
        (other/'second.bin').write_bytes(b'second'*20000)
        (other/'conflict.bin').write_bytes(b'new')
        (remote/'target').mkdir();(remote/'target'/'conflict.bin').write_bytes(b'old')
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            server.root=remote;server.offsets=[];th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            p=ui.default_profile('Explorer');p.update(host='127.0.0.1',port=server.server_address[1],local=str(local),timeout=3);s=self.app.add(p,'');s.toggle()
            try:
                self.pump(lambda:s.connected and not s.busy);self.root.update()
                t=s.remote.tree;row=next(i for i,e in s.remote.entries.items() if e.name=='target');x,y,w,h=t.bbox(row)
                # Reject drops outside REMOTE, stale directory snapshots and inactive tabs.
                with patch.object(s,'external_upload') as upload,patch.object(ui.messagebox,'showinfo'):
                    self.app.handle_external_drop(s,'/',s.local.winfo_rootx()+5,s.local.winfo_rooty()+5,[str(src/'pack')])
                    self.app.handle_external_drop(s,'/stale',t.winfo_rootx()+x+5,t.winfo_rooty()+y+5,[str(src/'pack')]);upload.assert_not_called()
                with patch.object(s,'show_errors'),patch.object(ui,'ask_overwrite',side_effect=AssertionError('Drop must not prompt for overwrite')):
                    self.app.external_drop.events.append((s,'/',t.winfo_rootx()+x+5,t.winfo_rooty()+y+5,[str(src/'ROM з пробілами.wsc'),str(src/'pack'),str(other/'conflict.bin'),str(other/'second.bin'),str(src/'pack')]))
                    # A second drop in blank space must enqueue in the current folder.
                    self.app.external_drop.events.append((s,'/',t.winfo_rootx()+10,t.winfo_rooty()+t.winfo_height()-10,[str(other/'second.bin')]))
                    self.pump(lambda:not self.app.external_drop.events and not s.busy and not s.pending,timeout=15)
                target=remote/'target'
                self.assertEqual((target/'ROM з пробілами.wsc').read_bytes(),(src/'ROM з пробілами.wsc').read_bytes())
                self.assertEqual((target/'pack'/'nested'/'game.bin').read_bytes(),(src/'pack'/'nested'/'game.bin').read_bytes())
                self.assertTrue((target/'pack'/'empty').is_dir())
                self.assertEqual((target/'second.bin').read_bytes(),(other/'second.bin').read_bytes())
                self.assertEqual((remote/'second.bin').read_bytes(),(other/'second.bin').read_bytes())
                self.assertEqual((target/'conflict.bin').read_bytes(),b'old')
                self.assertEqual(s.batch.snapshot()['total_files'],5);self.assertEqual(s.batch.snapshot()['completed'],4)
                self.assertEqual(s.batch.snapshot()['failed_files'],1);self.assertEqual(len(s.failed),1)
                self.assertEqual(server.connections,1);self.assertTrue(s.connected)
                self.assertTrue((src/'ROM з пробілами.wsc').exists())
                self.assertEqual(s.local.current,str(local));self.assertEqual(s.remote.current,'/')
            finally:
                if s.adapter:s.adapter.close();s.adapter=None
                server.shutdown();th.join()
    @unittest.skipUnless(os.name=='nt','Native WM_DROPFILES requires Windows')
    def test_native_explorer_message(self):
        # Inject a genuine shell-format HDROP into the registered window.
        # This tests native decoding, coordinate conversion and cleanup on Windows.
        import ctypes as c, struct
        from ctypes import wintypes as w
        p=ui.default_profile('Native drop');s=self.app.add(p,'');self.root.update()
        d=self.app.external_drop;self.assertTrue(d.supported,d.error)
        if d.mode!='wm_dropfiles':self.skipTest('Legacy fallback not active (TkDND installed)')
        hwnd=s.remote.tree.winfo_id();self.assertIn(hwnd,d.targets)
        s.remote.current='/target';path=str(self.base/'Ім’я файлу.bin')
        payload=struct.pack('<IiiII',20,10,50,0,1)+(path+'\0\0').encode('utf-16-le')
        k=c.WinDLL('kernel32',use_last_error=True);u=c.WinDLL('user32',use_last_error=True)
        k.GlobalAlloc.argtypes=(w.UINT,c.c_size_t);k.GlobalAlloc.restype=w.HANDLE
        k.GlobalLock.argtypes=(w.HANDLE,);k.GlobalLock.restype=c.c_void_p
        k.GlobalUnlock.argtypes=(w.HANDLE,);k.GlobalUnlock.restype=w.BOOL
        k.GlobalFree.argtypes=(w.HANDLE,);k.GlobalFree.restype=w.HANDLE
        u.SendMessageW.argtypes=(w.HWND,w.UINT,w.WPARAM,w.LPARAM);u.SendMessageW.restype=c.c_ssize_t
        handle=k.GlobalAlloc(0x42,len(payload));self.assertTrue(handle)
        ptr=k.GlobalLock(handle)
        if not ptr:k.GlobalFree(handle);self.fail('GlobalLock failed')
        c.memmove(ptr,payload,len(payload));k.GlobalUnlock(handle)
        u.SendMessageW(hwnd,0x0233,handle,0)  # receiver frees HDROP via DragFinish
        self.assertEqual(len(d.events),1)
        session,folder,x,y,paths=d.events.popleft();self.assertIs(session,s);self.assertEqual(folder,'/target');self.assertEqual(paths,[path])
        self.assertEqual((x,y),(s.remote.tree.winfo_rootx()+10,s.remote.tree.winfo_rooty()+50))
if __name__=='__main__':unittest.main(verbosity=2)
