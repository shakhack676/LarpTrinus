import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import discovery
import network_config as network
import headsets

class DiscoveryTests(unittest.TestCase):
    key=bytes(range(32))
    nonce=bytes(range(16))
    def test_wire_authentication_and_nonce(self):
        nonce,request=discovery.query(self.key,self.nonce)
        self.assertEqual(len(request),96)
        self.assertEqual(discovery.decode_query(self.key,request),nonce)
        self.assertIsNone(discovery.decode_query(bytes(32),request))
        self.assertIsNone(discovery.decode_query(self.key,request[:-1]))
        reply=discovery.response(self.key,nonce,network.DEFAULT,{'name':'Padrão','ipd_mm':64})
        self.assertEqual(len(reply),94)
        parsed=discovery.decode_response(self.key,nonce,reply)
        self.assertEqual(parsed['name'],'Padrão')
        self.assertEqual(parsed['video'],4243)
        self.assertAlmostEqual(parsed['ipd_mm'],64)
        self.assertIsNone(discovery.decode_response(self.key,bytes(16),reply))
        self.assertIsNone(discovery.decode_response(bytes(32),nonce,reply))
        self.assertIsNone(discovery.decode_response(self.key,nonce,reply[:-1]+bytes([reply[-1]^1])))

    def test_udp_authenticated_only(self):
        server=discovery.DiscoveryServer(self.key,network.DEFAULT,lambda: {'name':'Teste','ipd_mm':62},bind=('127.0.0.1',0))
        client=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        client.settimeout(.15)
        try:
            target=server.sock.getsockname()
            _,bad=discovery.query(bytes(32),self.nonce)
            client.sendto(bad,target); server.poll()
            with self.assertRaises(socket.timeout): client.recv(256)
            _,good=discovery.query(self.key,self.nonce)
            client.sendto(good,target); server.poll()
            reply,_=client.recvfrom(256)
            self.assertLessEqual(len(reply),len(good))
            self.assertEqual(discovery.decode_response(self.key,self.nonce,reply)['ipd_mm'],62)
        finally:
            client.close(); server.close()

    def test_invalid_headset_and_ports(self):
        with self.assertRaises(ValueError):
            discovery.response(self.key,self.nonce,network.DEFAULT,{'name':'x','ipd_mm':float('nan')})
        with self.assertRaises(ValueError):
            discovery.response(self.key,self.nonce,{**network.DEFAULT,'video':10},{'name':'x','ipd_mm':64})

class SettingsTests(unittest.TestCase):
    def test_ports_persistence(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
            self.assertEqual(network.load(),network.DEFAULT)
            custom={**network.DEFAULT,'video':5001}
            network.save(custom)
            self.assertEqual(network.load(),custom)
            for invalid in ({**custom,'video':4242},{**custom,'pose':0},{**custom,'pose':True}):
                with self.assertRaises(ValueError): network.save(invalid)
            self.assertEqual(network.load(),custom)

    def test_headset_profiles(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
            self.assertEqual(headsets.current()['ipd_mm'],64)
            headsets.save('Meu visor',63.5)
            self.assertEqual(headsets.current(),{'name':'Meu visor','ipd_mm':63.5})
            headsets.save('Largo',68)
            self.assertIn('Meu visor',headsets.load()[0])
            for name,ipd in [('',64),('x\0y',64),('x'*32,64),('x',float('nan')),('x',81)]:
                with self.assertRaises(ValueError): headsets.save(name,ipd)
            self.assertEqual(headsets.current()['name'],'Largo')

class HeadlessIntegrationTests(unittest.TestCase):
    def test_bridge_uses_configured_ports(self):
        import json
        import select
        import subprocess
        import time
        # Reserve distinct ephemeral UDP ports while choosing the configuration.
        held=[]
        try:
            for _ in range(4):
                sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
                sock.bind(('127.0.0.1',0)); held.append(sock)
            values=[s.getsockname()[1] for s in held]
        finally:
            for sock in held: sock.close()
        ports=dict(zip(('discovery','orientation','video','pose'),values))
        key=bytes(range(32))
        bridge=Path(__file__).resolve().parents[1]/'linux/bridge.py'
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'larp-trinus'; folder.mkdir()
            (folder/'ports.json').write_text(json.dumps(ports))
            env=dict(os.environ,XDG_CONFIG_HOME=d,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(bridge.parent))
            for k in ('DISPLAY','WAYLAND_DISPLAY','XDG_RUNTIME_DIR'): env.pop(k,None)
            child=subprocess.Popen([sys.executable,'-c','import bridge; bridge.main()', '--headless','--dry-run','--key',key.hex()],
                env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                ready,_,_=select.select([child.stdout],[],[],5)
                self.assertTrue(ready,'Servidor não iniciou')
                line=child.stdout.readline()
                self.assertIn(str(ports['orientation']),line)
                client=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
                try:
                    client.settimeout(3)
                    nonce,request=discovery.query(key)
                    client.sendto(request,('127.0.0.1',ports['discovery']))
                    reply,_=client.recvfrom(256)
                    result=discovery.decode_response(key,nonce,reply)
                    self.assertEqual(result['orientation'],ports['orientation'])
                    self.assertEqual(result['video'],ports['video'])
                    self.assertEqual(result['pose'],ports['pose'])
                finally: client.close()
            finally:
                child.terminate()
                try: child.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill(); child.communicate()
