"""Exercise the headless receiver with synthetic packets and no input device."""
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'linux'))
from bridge import encode

@unittest.skipUnless(sys.platform.startswith('linux'),'Linux only')
class TrackingProcessTests(unittest.TestCase):
    def exercise(self,enabled):
        with tempfile.TemporaryDirectory() as tmp:
            ports={}
            held=[]
            try:
                for name in ('discovery','orientation','video','pose'):
                    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM if name=='video' else socket.SOCK_DGRAM)
                    sock.bind(('127.0.0.1',0))
                    held.append(sock); ports[name]=sock.getsockname()[1]
            finally:
                for sock in held: sock.close()
            config=Path(tmp)/'larp-trinus'
            config.mkdir()
            (config/'ports.json').write_text(json.dumps(ports))
            env=os.environ.copy()
            for k in ('DISPLAY','WAYLAND_DISPLAY'): env.pop(k,None)
            env.update(XDG_CONFIG_HOME=tmp,XDG_RUNTIME_DIR=tmp,PYTHONDONTWRITEBYTECODE='1')
            key=bytes(range(32))
            env['PYTHONPATH']=str(ROOT/'linux')
            cmd=[sys.executable,'-u','-c','import bridge; bridge.main()','--headless','--dry-run','--key',key.hex()]
            if enabled: cmd.append('--enable-tracking')
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,bufsize=0)
            try:
                ready,_,_=select.select([proc.stdout],[],[],5)
                self.assertTrue(ready,'Servidor não iniciou')
                self.assertIn(b'UDP port',proc.stdout.readline())
                self.assertIn(b'Pairing key',proc.stdout.readline())
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:
                    for seq,yaw in enumerate((0.,.05,.1)):
                        sender.sendto(encode(key,bytes(16),seq,1,yaw,0.),('127.0.0.1',ports['orientation']))
                ready,_,_=select.select([proc.stdout],[],[],2 if enabled else .3)
                self.assertEqual(bool(ready),enabled)
                if enabled: self.assertIn(b'motion',proc.stdout.readline())
            finally:
                proc.terminate()
                out,err=proc.communicate(timeout=5)
            self.assertIn(b'--dry-run',err)
            self.assertIn('não move o mouse real'.encode(),err)

    def test_disabled_by_default(self): self.exercise(False)
    def test_explicit_simulation(self): self.exercise(True)
