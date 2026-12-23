"""Authenticated, non-amplifying LAN discovery. No secret is sent."""
import hmac
import math
import secrets
import socket
import struct
import time

QUERY=struct.Struct('!4s16s44s')
REPLY=struct.Struct('!4s16sHHHf32s')
TAG=32

def mac(key,data): return hmac.digest(key,data,'sha256')

def query(key,nonce=None):
    nonce=nonce or secrets.token_bytes(16)
    if len(nonce)!=16: raise ValueError('Nonce inválido')
    data=QUERY.pack(b'LRD1',nonce,bytes(44))
    return nonce,data+mac(key,b'discover'+data)

def decode_query(key,raw):
    if len(raw)!=QUERY.size+TAG: return None
    data,tag=raw[:-TAG],raw[-TAG:]
    if not hmac.compare_digest(tag,mac(key,b'discover'+data)): return None
    magic,nonce,pad=QUERY.unpack(data)
    return nonce if magic==b'LRD1' and pad==bytes(44) else None

def response(key,nonce,ports,headset):
    name,ipd=headset['name'],headset['ipd_mm']
    encoded=name.encode('utf-8')
    if len(encoded)>31 or not math.isfinite(ipd) or not 50<=ipd<=80:
        raise ValueError('Headset inválido')
    p=[ports[k] for k in ('orientation','video','pose')]
    if any(not 1024<=v<=65535 for v in p): raise ValueError('Porta inválida')
    data=REPLY.pack(b'LRR1',nonce,*p,ipd/1000,encoded)
    return data+mac(key,b'response'+data)

def decode_response(key,nonce,raw):
    if len(raw)!=REPLY.size+TAG: return None
    data,tag=raw[:-TAG],raw[-TAG:]
    if not hmac.compare_digest(tag,mac(key,b'response'+data)): return None
    magic,received,orientation,video,pose,ipd,name=REPLY.unpack(data)
    if magic!=b'LRR1' or received!=nonce or not all(1024<=v<=65535 for v in (orientation,video,pose)):
        return None
    if not math.isfinite(ipd) or not .0499<=ipd<=.0801: return None
    try: name=name.split(b'\0',1)[0].decode('utf-8')
    except UnicodeDecodeError: return None
    return dict(orientation=orientation,video=video,pose=pose,ipd_mm=round(ipd*1000,1),name=name)

class DiscoveryServer:
    def __init__(self,key,ports,headset,bind=None):
        self.key,self.ports,self.headset=key,ports,headset
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try: self.sock.bind(bind or ('0.0.0.0',ports['discovery']))
        except BaseException: self.sock.close(); raise
        self.sock.setblocking(False)
        self.window=time.monotonic()
        self.count=0
        self.pairing=None
        self.enabled=True

    def poll(self):
        now=time.monotonic()
        if now-self.window>=1:
            self.window=now; self.count=0
        for _ in range(32):
            try: raw,addr=self.sock.recvfrom(256)
            except BlockingIOError: break
            if not self.enabled: continue
            if self.pairing:
                reply=self.pairing.reply(raw)
                if reply:
                    try: self.sock.sendto(reply,addr)
                    except OSError: pass
                    continue
            nonce=decode_query(self.key,raw)
            if nonce is None or self.count>=20: continue
            self.count+=1
            try:
                reply=response(self.key,nonce,self.ports,self.headset())
                # Responses must never exceed the authenticated request size.
                if len(reply)<=len(raw): self.sock.sendto(reply,addr)
            except (OSError,ValueError): pass

    def close(self): self.sock.close()
