import os
from pathlib import Path
import shutil
import socket
import ssl
import sys
import threading
import tempfile
from unittest.mock import patch
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from quick_pair import Pairing, QUERY, REPLY, CREDENTIALS, pairing_code, recv_exact
from discovery import DiscoveryServer

PORTS=dict(discovery=4241,orientation=4242,video=4243,pose=4244)

@unittest.skipUnless(shutil.which('openssl'),'OpenSSL indisponível')
class PairTests(unittest.TestCase):
    def test_pairing_requires_both_confirmations(self):
        key=os.urandom(32)
        tmp=tempfile.TemporaryDirectory()
        env=patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp.name})
        env.start()
        pair=Pairing(key,PORTS,lambda:dict(name='Padrão',ipd_mm=64))
        try:
            nonce=os.urandom(16)
            request=QUERY.pack(b'LRP3',nonce,bytes(44))
            reply=pair.reply(request)
            self.assertEqual(len(reply),len(request))
            self.assertEqual(REPLY.unpack(reply)[:3],(b'LRP4',nonce,pair.port))
            self.assertIsNone(pair.reply(b'invalid'))
            context=ssl._create_unverified_context()
            with context.wrap_socket(socket.create_connection(('127.0.0.1',pair.port)),server_hostname='localhost') as sock:
                client_nonce=os.urandom(16)
                sock.sendall(client_nonce)
                code,addr,approval,decision=pair.events.get(timeout=5)
                self.assertIsNone(code)
                decision[0]=True
                approval.set()
                sock.sendall(b'Y')
                result=CREDENTIALS.unpack(recv_exact(sock,CREDENTIALS.size))
                self.assertEqual(result[0],key)
                self.assertEqual(result[1:5],(4241,4242,4243,4244))
        finally:
            pair.close()
            pair.thread.join(3)
            env.stop()
            tmp.cleanup()

    def test_rejection_does_not_release_key(self):
        tmp=tempfile.TemporaryDirectory()
        env=patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp.name})
        env.start()
        pair=Pairing(os.urandom(32),PORTS,lambda:dict(name='Padrão',ipd_mm=64))
        try:
            with ssl._create_unverified_context().wrap_socket(
                    socket.create_connection(('127.0.0.1',pair.port)),server_hostname='localhost') as sock:
                sock.sendall(os.urandom(16))
                _,_,approval,decision=pair.events.get(timeout=5)
                approval.set()
                sock.sendall(b'Y')
                self.assertEqual(sock.recv(1),b'')
        finally:
            pair.close()
            pair.thread.join(3)
            env.stop()
            tmp.cleanup()
