import tempfile, unittest, posixpath, threading, socketserver, socket, os
from pathlib import Path
from backend import FTP, parse_list, remote_join, safe_local_child, upload_tree, download_tree, Entry

# A deliberately small loopback FTP fixture. Exercises the real ftplib transport and LIST fallback.
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.server.connections=getattr(self.server,'connections',0)+1
        self.cwd='/'; self.data=None; self.offset=0; self.rename_source=None; self.reply('220 LocalFTP test')
        try:
            for raw in self.rfile:
                command,_,arg=raw.decode().strip('\r\n').partition(' '); command=command.upper()
                if command=='USER':self.reply('331 Password required')
                elif command=='PASS':self.reply('230 OK')
                elif command in ('TYPE','NOOP'):
                    if command=='NOOP' and getattr(self.server,'drop_noop',False):self.server.drop_noop=False;return
                    if command=='NOOP' and getattr(self.server,'reject_noop',False):self.reply('502 Unsupported')
                    else:self.reply('200 OK')
                elif command=='SIZE':
                    try:self.reply('213 '+str(self.path(arg).stat().st_size))
                    except OSError:self.reply('550 Missing')
                elif command=='MDTM':self.reply('213 20261203120000')
                elif command=='REST':
                    if getattr(self.server,'no_rest',False):self.reply('502 REST unsupported')
                    else:self.offset=int(arg);self.server.offsets.append(self.offset);self.reply('350 Restarting')
                elif command=='PWD':self.reply(f'257 "{self.cwd}"')
                elif command=='CWD':
                    target=posixpath.normpath(posixpath.join(self.cwd,arg)); p=self.path(target)
                    if p.is_dir():self.cwd=target;self.reply('250 OK')
                    else:self.reply('550 Missing')
                elif command=='PASV':
                    if self.data:self.data.close()
                    self.data=socket.socket();self.data.bind(('127.0.0.1',0));self.data.listen();self.data.settimeout(3);port=self.data.getsockname()[1];self.reply(f'227 Entering Passive Mode (127,0,0,1,{port//256},{port%256})')
                elif command=='MLSD':
                    self.server.mlsd_calls=getattr(self.server,'mlsd_calls',0)+1
                    if self.data:self.data.close();self.data=None
                    self.reply('502 Not implemented')
                elif command in ('LIST','STOR','RETR'):
                    self.reply('150 Opening data'); conn,_=self.data.accept()
                    with conn:
                        if command=='LIST':
                            lines=[]
                            for p in self.path(self.cwd).iterdir():lines.append(f"{'d' if p.is_dir() else '-'}rwxr-xr-x 1 root root {p.stat().st_size} Dec 03 12:00 {p.name}\r\n")
                            conn.sendall(''.join(lines).encode())
                        elif command=='STOR':
                            with self.path(arg).open('r+b' if self.offset else 'wb') as f:
                                f.seek(self.offset)
                                if getattr(self.server,'drop_upload',False):
                                    self.server.drop_upload=False;f.write(conn.recv(65536));return
                                while b:=conn.recv(65536):f.write(b)
                        else:
                            data=self.path(arg).read_bytes()[self.offset:]
                            if getattr(self.server,'drop_download',False):
                                self.server.drop_download=False;conn.sendall(data[:65536]);return
                            conn.sendall(data)
                    self.offset=0
                    self.data.close();self.data=None;self.reply('226 Complete')
                elif command=='RNFR':
                    self.rename_source=self.path(arg)
                    self.reply('350 Ready' if self.rename_source.exists() else '550 Missing')
                elif command=='RNTO':
                    try:
                        dest=self.path(arg)
                        if dest.exists():raise FileExistsError(dest)
                        self.rename_source.rename(dest);self.reply('250 Renamed')
                    except (OSError,AttributeError):self.reply('550 Rename failed')
                    self.rename_source=None
                elif command in ('DELE','RMD'):
                    try:
                        target=self.path(arg);target.rmdir() if command=='RMD' else target.unlink();self.reply('250 Deleted')
                    except OSError:self.reply('550 Delete failed')
                elif command=='MKD':
                    try:self.path(arg).mkdir();self.reply('257 Created')
                    except OSError:self.reply('550 Exists')
                elif command=='QUIT':self.reply('221 Bye');break
                else:self.reply('502 Not implemented')
        finally:
            if self.data:self.data.close()
    def reply(self,s):self.wfile.write((s+'\r\n').encode());self.wfile.flush()
    def path(self,s):return self.server.root / posixpath.normpath(posixpath.join(self.cwd,s)).lstrip('/')
class Tests(unittest.TestCase):
    def test_server_side_move(self):
        from remote_move import move_items
        with tempfile.TemporaryDirectory() as tmp, socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            root=Path(tmp);server.root=root;server.offsets=[];(root/'from').mkdir();(root/'to').mkdir();(root/'from'/'game').mkdir();(root/'from'/'game'/'rom.bin').write_bytes(b'rom');(root/'from'/'save.bin').write_bytes(b'save')
            th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            a=FTP(dict(host='127.0.0.1',port=server.server_address[1],protocol='FTP',username='anonymous',passive=True,timeout=3,encoding='utf-8'),'')
            try:
                a.connect();items=a.list('/from')[1]
                (root/'to'/'save.bin').write_bytes(b'keep')
                with self.assertRaises(FileExistsError):move_items(a,'/from','/to',items)
                self.assertTrue((root/'from'/'game').exists());self.assertEqual((root/'to'/'save.bin').read_bytes(),b'keep');(root/'to'/'save.bin').unlink()
                with self.assertRaises(ValueError):move_items(a,'/from','/from/game',[next(e for e in items if e.directory)])
                self.assertEqual(move_items(a,'/from','/to',items),2);self.assertEqual((root/'to'/'game'/'rom.bin').read_bytes(),b'rom');self.assertEqual((root/'to'/'save.bin').read_bytes(),b'save');self.assertFalse(list((root/'from').iterdir()))
            finally:a.close();server.shutdown();th.join()
    def test_batch_totals(self):
        from transfer_stats import Batch, Work
        t=[0.];b=Batch(lambda:t[0]);b.add('a');b.add('b');b.start('a');b.plan('a',[Work(Entry('folder',True),'/folder',Path('folder')),Work(Entry('f',False,100),'/folder/f',Path('f'))]);self.assertIsNone(b.snapshot()['total']);b.plan('b',[Work(Entry('g',False,300),'/g',Path('g'))]);b.begin('f',100);t[0]=2.;b.progress(50);x=b.snapshot();self.assertEqual((x['total_files'],x['remaining'],x['total'],x['done'],x['percent']),(2,2,400,50,12.5));self.assertAlmostEqual(x['eta'],14);self.assertEqual(b.file_speed,25);b.complete(100);b.finish(True);b.start('b');b.begin('g',300);b.progress(300);b.complete(300);b.finish(True);x=b.snapshot();self.assertEqual((x['completed'],x['remaining'],x['percent']),(2,0,100))

    def test_cached_batch_sizes(self):
        from transfer_stats import Batch, Work
        b=Batch();b.add('a');b.plan('a',[Work(Entry('a',False,None),'/a',Path('a')),Work(Entry('b',False,20),'/b',Path('b'))]);b.start('a');self.assertIsNone(b.snapshot()['total']);b.begin('a',10);self.assertEqual(b.snapshot()['total'],30);b.complete(11);self.assertEqual(b.snapshot()['total'],31);b.begin('b',20);b.fail_file('b',20);b.finish(False);b.retry('a');b.plan('a',[Work(Entry('b',False,20),'/b',Path('b'))]);self.assertEqual((b.snapshot()['total'],b.snapshot()['done'],b.snapshot()['completed']),(31,11,1))

    def test_listing(self):
        data=parse_list(['drwxr-xr-x 1 root root 0 Dec 03 12:00 Games','-rw-r--r-- 1 root root 123 Dec 03 12:00 A file.iso','12-03-26  12:30PM       <DIR>          Saves','12-03-26  12:30PM       4          test.txt'])
        self.assertEqual([(x.name,x.directory) for x in data],[('Games',True),('A file.iso',False),('Saves',True),('test.txt',False)])
        with self.assertRaises(ValueError):parse_list(['unrecognized format'])
    def test_traversal(self):
        for x in ['..','a/b','a\\b','a\r\nb']:
            with self.assertRaises(ValueError):safe_local_child('/tmp',x)
    def test_resume_real_ftp(self):
        from resilience import Resilient
        for no_rest in (False,True):
            with self.subTest(no_rest=no_rest), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp); serverdir=root/'server';serverdir.mkdir();src=root/'src.bin';src.write_bytes(os.urandom(700000));out=root/'out.bin';out.touch()
                with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
                    server.root=serverdir;server.offsets=[];server.no_rest=no_rest;server.drop_upload=True;server.drop_download=True
                    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                    p=dict(protocol='FTP',host='127.0.0.1',port=server.server_address[1],username='test',timeout=3,encoding='utf-8',passive=True)
                    notices=[];a=Resilient(lambda:FTP(p,'test'),lambda:None,notices.append);a.wait=lambda n:(a.close(),notices.append('retry'))
                    try:
                        a.connect();a.upload(src,'/test.bin',lambda n:None);self.assertEqual(src.read_bytes(),(serverdir/'test.bin').read_bytes());a.download('/test.bin',out,lambda n:None);self.assertEqual(src.read_bytes(),out.read_bytes());self.assertGreaterEqual(notices.count('retry'),2)
                        if not no_rest:self.assertEqual(len(server.offsets),2);self.assertTrue(all(n>0 for n in server.offsets))
                        else:self.assertTrue(any('restarting' in n for n in notices))
                    finally:a.close();server.shutdown();thread.join()
    def test_lan_scan(self):
        from discovery import scan
        from threading import Event
        # Scan deliberately limited to one private test IP; loopback fixture uses a loopback /32.
        with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();found=[]
            try:scan('127.0.0.1/32',[server.server_address[1]],Event(),lambda *a:found.append(a));self.assertEqual(found[0][:3],('127.0.0.1',server.server_address[1],'FTP'))
            finally:server.shutdown();thread.join()
    def test_real_ftp(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); remote=base/'server';remote.mkdir(); source=base/'source';source.mkdir(); out=base/'out';out.mkdir(); (source/'folder').mkdir();(source/'folder'/'file.bin').write_bytes(os.urandom(300000));
            with socketserver.ThreadingTCPServer(('127.0.0.1',0),Handler) as server:
                server.root=remote;thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                p=dict(protocol='FTP',host='127.0.0.1',port=server.server_address[1],username='xbox',timeout=3,encoding='utf-8',passive=True)
                a=FTP(p,'xbox');check=lambda:None; report=lambda name,total:lambda n:None
                try:
                    self.assertEqual(a.connect(),'/');upload_tree(a,source/'folder','/folder',check,report,False); self.assertEqual((remote/'folder'/'file.bin').read_bytes(),(source/'folder'/'file.bin').read_bytes()); _,entries=a.list('/'); self.assertEqual(entries[0].name,'folder');download_tree(a,entries[0],'/folder',out/'folder',check,report,False);self.assertEqual((out/'folder'/'file.bin').read_bytes(),(source/'folder'/'file.bin').read_bytes());
                    with self.assertRaises(FileExistsError):download_tree(a,entries[0],'/folder',out/'folder',check,report,False)
                finally:a.close();server.shutdown();thread.join()
    def test_upload_lists_each_folder_once(self):
        class Fake:
            def __init__(self):self.lists=0;self.uploads=[]
            def ensure_dir(self,p):pass
            def list(self,p):self.lists+=1;return p,[Entry('old.bin',False,1)] if p=='/dst' else []
            def upload(self,l,r,cb):self.uploads.append(r)
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'pack';(src/'sub').mkdir(parents=True)
            for i in range(20):(src/f'{i}.bin').write_bytes(b'x');(src/'sub'/f'{i}.bin').write_bytes(b'y')
            a=Fake();upload_tree(a,src,'/dst/pack',lambda:None,lambda n,t:(lambda b:None),False)
            self.assertEqual(len(a.uploads),40);self.assertEqual(a.lists,2)
            (Path(tmp)/'old.bin').write_bytes(b'z');a=Fake()
            with self.assertRaises(FileExistsError):upload_tree(a,Path(tmp)/'old.bin','/dst/old.bin',lambda:None,lambda n,t:(lambda b:None),False)
    def test_mlsd_time(self):
        from backend import mlsd_time
        self.assertRegex(mlsd_time('20240102030405'),r'^2024-01-0[12] \d\d:\d\d$');self.assertEqual(mlsd_time('weird'),'weird')
    def test_ukrainian_translation(self):
        import i18n
        old=i18n.LANG;i18n.set_language('uk')
        try:
            self.assertEqual(i18n.tr('Connect'),'Підключити');self.assertEqual(i18n.tr('21 items'),'21 елемент');self.assertEqual(i18n.tr('3 items'),'3 елементи')
            self.assertEqual(i18n.tr('Start the FTP app on your PS3, then press Connect.'),'Запустіть FTP-програму на PS3, потім натисніть «Підключити».')
            self.assertEqual(i18n.tr('192.168.1.5'),'192.168.1.5');self.assertEqual(i18n.tr('Queue (4)'),'Черга (4)')
            i18n.set_language('en');self.assertEqual(i18n.tr('Connect'),'Connect')
        finally:i18n.set_language(old)

class ShortDate(unittest.TestCase):
    def test_short_date(self):
        import localftp as ui
        self.assertEqual(ui.short_date('2026-12-20 17:50','2026-12-20'),'17:50')
        self.assertEqual(ui.short_date('2026-11-02 09:05','2026-12-20'),'02.11 09:05')
        self.assertEqual(ui.short_date('2025-03-01 10:00','2026-12-20'),'01.03.2025')
        self.assertEqual(ui.short_date('',None),'')

if __name__=='__main__':unittest.main(verbosity=2)
