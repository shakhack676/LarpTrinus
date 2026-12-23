"""Opt-in LAN pairing over TLS with a code verified on both screens."""
import hashlib
import ipaddress
from pathlib import Path
import queue
import secrets
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time

QUERY = struct.Struct('!4s16s44s')
REPLY = struct.Struct('!4s16sH42s')
CREDENTIALS = struct.Struct('!32sHHHHf32s')

def pairing_code(cert_der, nonce):
    if len(nonce) != 16: raise ValueError('Nonce inválido')
    h = hashlib.sha256(cert_der + nonce).hexdigest()[:12].upper()
    return '-'.join(h[i:i+4] for i in range(0, 12, 4))

def recv_exact(sock, n):
    out = bytearray()
    while len(out) < n:
        b = sock.recv(n-len(out))
        if not b: raise EOFError()
        out.extend(b)
    return bytes(out)

def identity():
    """Persistent, private TLS identity for trust-on-first-use pairing."""
    import fcntl, os
    root = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config'))) / 'larp-trinus/pairing'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid():
        raise PermissionError('Diretório de identidade inválido')
    root.chmod(0o700)
    cert, priv = root/'cert.pem', root/'key.pem'
    with (root/'identity.lock').open('a') as lock:
        os.chmod(lock.name, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (cert.exists() and priv.exists()):
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                c, k = Path(tmp)/'cert.pem', Path(tmp)/'key.pem'
                subprocess.run(['openssl','req','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256',
                    '-sha256','-nodes','-keyout',str(k),'-out',str(c),'-days','3650',
                    '-subj','/CN=Larp Trinus pairing'], check=True, timeout=15,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                k.chmod(0o600); c.chmod(0o600)
                k.replace(priv); c.replace(cert)
        priv.chmod(0o600)
    return cert, priv

class Pairing:
    def __init__(self, key, ports, headset, persistent=False):
        self.key, self.ports, self.headset = key, ports, headset
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.persistent = persistent
        self.deadline = float("inf") if persistent else time.monotonic() + 120
        self.pending = None
        self.conn = None
        self.temp = tempfile.TemporaryDirectory(prefix='larp-pair-')
        self.sock = None
        try:
            cert, priv = identity()
            self.der = ssl.PEM_cert_to_DER_cert(cert.read_text())
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.minimum_version = ssl.TLSVersion.TLSv1_2
            self.context.load_cert_chain(str(cert), str(priv))
            self.sock = socket.socket()
            self.sock.bind(('0.0.0.0',0))
            self.sock.listen(4)
            self.sock.settimeout(.5)
            self.port = self.sock.getsockname()[1]
            self.thread = threading.Thread(target=self.run,daemon=True)
            self.thread.start()
        except BaseException:
            if self.sock: self.sock.close()
            self.temp.cleanup()
            raise

    def active(self):
        return not self.stop.is_set() and time.monotonic() < self.deadline

    def reply(self, raw):
        if not self.active() or len(raw) != QUERY.size: return None
        magic, nonce, pad = QUERY.unpack(raw)
        if magic != b'LRP3' or pad != bytes(44): return None
        return REPLY.pack(b'LRP4', nonce, self.port, bytes(42))

    def run(self):
        try:
            while self.active():
                try: conn, addr = self.sock.accept()
                except socket.timeout: continue
                except OSError: break
                try:
                    ip = ipaddress.ip_address(addr[0])
                    if not (ip.is_private or ip.is_loopback): continue
                    conn.settimeout(8)
                    with self.context.wrap_socket(conn,server_side=True) as tls:
                        self.conn = tls
                        nonce = recv_exact(tls,16)
                        code = None
                        approval = threading.Event()
                        decision = [False]
                        self.pending = approval
                        self.events.put((code,addr[0],approval,decision))
                        tls.settimeout(50)
                        if recv_exact(tls,1) != b'Y': continue
                        if not approval.wait(min(45,max(0,self.deadline-time.monotonic()))): continue
                        if not self.active() or not decision[0]: continue
                        h = self.headset()
                        name = h['name'].encode('utf-8')
                        if len(name)>31: continue
                        data = CREDENTIALS.pack(self.key,*(self.ports[k] for k in
                            ('discovery','orientation','video','pose')),h['ipd_mm']/1000,name)
                        tls.sendall(data)
                        self.events.put(('connected',addr[0],None,None))
                        if not self.persistent: break
                except (OSError,ValueError,EOFError,ssl.SSLError): pass
                finally:
                    self.conn = None
                    self.pending = None
                    conn.close()
        finally:
            self.stop.set()
            self.sock.close()
            self.temp.cleanup()

    def close(self):
        self.stop.set()
        if self.pending: self.pending.set()
        if self.conn:
            try: self.conn.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.sock.close()
