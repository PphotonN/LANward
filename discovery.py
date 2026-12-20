"""Bounded, user-initiated LAN FTP/SFTP greeting discovery; no login attempts."""
import ipaddress, socket, concurrent.futures

def suggested_network():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1',9));return str(ipaddress.ip_network(s.getsockname()[0]+'/24',strict=False))
    except OSError:return '192.168.1.0/24'
    finally:s.close()

def scan(network,ports,stop,found):
    net=ipaddress.ip_network(network,strict=False)
    if net.version!=4 or net.num_addresses>256 or not (net.is_private or net.is_link_local):raise ValueError('Use a local IPv4 network, /24 or smaller')
    ports=list(dict.fromkeys(int(p) for p in ports))
    if not ports or len(ports)>8 or any(not 1<=p<=65535 for p in ports):raise ValueError('Enter 1–8 valid ports')
    def probe(target):
        if stop.is_set():return
        host,port=target
        try:
            with socket.create_connection((host,port),timeout=.45) as sock:
                sock.settimeout(.65);banner=sock.recv(512).decode('utf-8','replace').strip().splitlines()
                if banner and (banner[0].startswith('220') or banner[0].startswith('SSH-')):found(host,port,'SFTP' if banner[0].startswith('SSH-') else 'FTP',banner[0][:150])
        except OSError:pass
    with concurrent.futures.ThreadPoolExecutor(max_workers=48) as pool:
        list(pool.map(probe,((str(h),p) for h in net.hosts() for p in ports)))
