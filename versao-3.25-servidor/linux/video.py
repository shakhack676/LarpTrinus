"""Authenticated video transport. JPEG and H.264 access units over LAN TCP."""
import hmac
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from gpu import Adaptive, encoder_args

MAX_FRAME=4*1024*1024

def digest(key,data): return hmac.digest(key,data,'sha256')

def read_exact(sock,count):
    data=bytearray()
    while len(data)<count:
        chunk=sock.recv(count-len(data))
        if not chunk: raise EOFError('connection closed')
        data.extend(chunk)
    return bytes(data)

def frame_packet(key,data):
    size=struct.pack('!I',len(data))
    return size+data+digest(key,size+data)

def input_args(source,size,fps,offset=(0,0),window_id=0):
    if source=='test': return ['-f','lavfi','-i',f'testsrc2=size=960x540:rate={fps}']
    if source=='x11-window':
        if not isinstance(window_id,int) or not 0<window_id<=0xffffffff: raise ValueError('Janela inválida')
        display=os.environ.get('DISPLAY','')
        if not display: raise RuntimeError('DISPLAY indisponível')
        return ['-f','x11grab','-draw_mouse','0','-window_id',str(window_id),'-framerate',str(fps),'-video_size',size,'-i',display]
    if source=='windows':
        return ['-f','gdigrab','-framerate',str(fps),'-draw_mouse','1','-i','desktop']
    if source in ('wayland','wayland-window'):
        return None
    display=os.environ.get('DISPLAY','')
    if not display: raise RuntimeError('DISPLAY indisponível')
    x,y=offset
    return ['-f','x11grab','-draw_mouse','0','-framerate',str(fps),'-video_size',size,
            '-i',display+(f'+{x},{y}' if x or y else '')]

def capture_layout(source, layout):
    """Desktop SBS output duplicates the full frame; packed sources retain stereo."""
    if layout == 'sbs' and source != 'steamvr':
        return 'mono'
    return layout

def filters(width,layout,codec):
    if layout=='fake':
        return (f"scale={width//2}:-2,split=2[l][r];"
                "[l]crop=iw-16:ih:16:0,pad=iw+16:ih:0:0[ll];"
                "[r]crop=iw-16:ih:0:0,pad=iw+16:ih:16:0[rr];[ll][rr]hstack")
    if layout=='mono' and codec!='mjpeg':
        return f'scale={width//2}:-2,split=2[l][r];[l][r]hstack'
    return f'scale={width}:-2'

def command(source,size,fps,quality,codec='mjpeg',width=960,mbps=6,layout='sbs',offset=(0,0),window_id=0):
    if source in ('wayland','wayland-window'):
        if codec!='mjpeg': raise ValueError('Wayland usa MJPEG nesta versão')
        return ['/usr/bin/python3',str(Path(__file__).with_name('portal_capture.py')),str(fps),str(quality),'2' if source=='wayland-window' else '1',str(width)]
    inp=input_args(source,size,fps,offset,window_id)
    vf=filters(width,layout,codec)
    if codec!='mjpeg': vf+=f',scale={width}:{width*9//16}' 
    args=['ffmpeg','-nostdin','-hide_banner','-loglevel','error']+inp+['-an','-filter_complex_threads','1']
    args+=['-filter_complex',vf+'[out]' if 'split=' in vf else vf+'[out]','-map','[out]','-r',str(fps)]
    if codec=='mjpeg':
        return args+['-q:v',str(quality),'-c:v','mjpeg','-threads','2','-f','image2pipe','pipe:1']
    return args+encoder_args(codec,mbps,fps)

def units(stream,codec):
    buf=bytearray()
    while True:
        chunk=os.read(stream.fileno(),65536)
        if not chunk: return
        buf.extend(chunk)
        if codec=='mjpeg':
            while True:
                start=buf.find(b'\xff\xd8')
                if start<0:
                    if len(buf)>1: del buf[:-1]
                    break
                end=buf.find(b'\xff\xd9',start+2)
                if end<0:
                    if start: del buf[:start]
                    break
                yield bytes(buf[start:end+2])
                del buf[:end+2]
        else:
            # H.264 access-unit delimiters inserted by h264_metadata.
            while True:
                matches=list(re.finditer(b'\x00\x00\x00?\x01\x09',buf))
                if len(matches)<2: break
                first,second=matches[0].start(),matches[1].start()
                # Preserve SPS/PPS preceding the first AUD.
                yield bytes(buf[:second])
                del buf[:second]
        if len(buf)>MAX_FRAME: raise ValueError('Frame muito grande')

class StreamServer:
    def __init__(self,key,port=4243,source='x11',size='1280x720',fps=15,quality=7,
                 codec='mjpeg',width=960,mbps=6,layout='sbs',adaptive=False,offset=(0,0),window_id=0):
        if source not in ('x11','x11-window','wayland','wayland-window','test','windows','steamvr') or not re.fullmatch(r'[1-9][0-9]{1,3}x[1-9][0-9]{1,3}',size):
            raise ValueError('Fonte ou tamanho inválido')
        if source=='x11-window' and (not isinstance(window_id,int) or not 0<window_id<=0xffffffff): raise ValueError('Janela inválida')
        if codec not in ('mjpeg','libx264','h264_nvenc','h264_amf','h264_qsv'):
            raise ValueError('Encoder inválido')
        if not 5<=fps<=60 or not 2<=quality<=20 or not 1<=mbps<=40 or width not in (640,960,1280,1920):
            raise ValueError('Qualidade inválida')
        if layout not in ('flat','mono','sbs','fake'): raise ValueError('Layout inválido')
        if source in ('wayland','wayland-window') and (codec!='mjpeg' or layout=='fake'):
            raise ValueError('Portal Wayland usa MJPEG sem conversão nesta versão')
        layout=capture_layout(source, layout)
        self.stop_event=threading.Event(); self.lock=threading.Lock()
        self.authenticated=False
        self.streaming=False
        self.process=self.client=None; self.error=''; self.stats='Aguardando cliente'
        self.codec=codec
        owner=self
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                if not owner.lock.acquire(False): return
                proc=None
                try:
                    owner.client=self.request; self.request.settimeout(5)
                    nonce=secrets.token_bytes(32); self.request.sendall(nonce)
                    if not hmac.compare_digest(read_exact(self.request,32),digest(key,b'client'+nonce)): return
                    owner.authenticated=True
                    session=digest(key,b'video'+nonce)
                    ctl=Adaptive(width,fps,mbps)
                    env=os.environ.copy()
                    for var in ('LD_LIBRARY_PATH','PYTHONHOME','TCL_LIBRARY','TK_LIBRARY'): env.pop(var,None)
                    while not owner.stop_event.is_set():
                        w,f,b=ctl.values()
                        src='x11' if source=='steamvr' else source
                        cmd=command(src,size,f,quality,codec,w,b,layout,offset,window_id)
                        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env)
                        owner.process=proc
                        meta=(b'LRM3'+bytes([{'mono':0,'sbs':1,'fake':1,'flat':2}[layout]])) if codec=='mjpeg' else (b'LRF3' if layout=='flat' else b'LRH3')+struct.pack('!HH',w,w*9//16)
                        self.request.sendall(meta+digest(session,meta))
                        last=time.monotonic(); restart=False
                        for frame in units(proc.stdout,codec):
                            if owner.stop_event.is_set(): break
                            start=time.monotonic()
                            self.request.sendall(frame_packet(session,frame))
                            owner.streaming=True
                            sent=time.monotonic(); interval=sent-last; last=sent
                            owner.stats=f'{codec} · {w}px · {f} FPS · {len(frame)*8/max(interval, .001)/1e6:.1f} Mb/s'
                            if adaptive and codec!='mjpeg' and ctl.observe(sent-start,interval):
                                restart=True; break
                        proc.terminate()
                        try: proc.wait(timeout=2)
                        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
                        proc.stdout.close(); proc=None; owner.process=None
                        if not restart:
                            if not owner.stop_event.is_set(): owner.error=('Portal encerrou. Confira suporte e autorização da fonte.' if src.startswith('wayland') else 'Encoder encerrou. Confira a fonte e o driver.')
                            break
                except (OSError,EOFError,ValueError,RuntimeError) as e: owner.error=str(e)
                finally:
                    if proc:
                        proc.terminate()
                        try: proc.wait(timeout=2)
                        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
                        proc.stdout.close()
                    owner.authenticated=False
                    owner.streaming=False
                    owner.process=owner.client=None
                    owner.lock.release()
        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address=True
            daemon_threads=True
        self.server=Server(('0.0.0.0',port),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
    def close(self):
        self.stop_event.set()
        if self.client:
            try: self.client.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        if self.process:
            try: self.process.terminate()
            except ProcessLookupError: pass
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=2)
