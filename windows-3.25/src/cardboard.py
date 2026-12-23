"""Experimental Cardboard transport and public std2 negotiation."""
import base64
import hashlib
import contextlib
import ipaddress
import json
import math
import os
import select
import socket
import struct
import sys
import subprocess
import threading
import time

from cardboard_capture import units
from windows_capture import commands
from windows_log import open_log

def subprocess_options():
    return {'creationflags':subprocess.CREATE_NO_WINDOW} if sys.platform=='win32' else {}


MAX_HELLO = 65536


def protocol_checksum(ref):
    """Public std2 checksum used by LinusTrinus, derived from the peer's ref.

    This is not a purchased license key. The proprietary meaning of the field
    beyond its observed wire format has not been verified.
    """
    if not isinstance(ref,str) or not ref or len(ref)>4096:
        raise ValueError('Referência de cliente inválida')
    module='_defaulttglibva'
    digest=hashlib.sha1((ref+module).encode('utf-8')).digest()
    return base64.b64encode(digest).decode('ascii')+module


def negotiation(ref, sensor_port, lens=True, fake_roll=False):
    """Build the std2 response. No activation or purchase data is generated."""
    return json.dumps(dict(version='std2', code=protocol_checksum(ref), videostream='mjpeg', sensorstream='normal',
        sensorport=sensor_port, sensorVersion=1, motionboost=False, nolens=not lens,
        convertimage=False, fakeroll=bool(fake_roll), source='None', project='Windows',
        proc='None', stroverlay=''), separators=(',', ':')).encode()


def exact(sock, count):
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count-len(data))
        if not chunk: raise EOFError()
        data.extend(chunk)
    return bytes(data)


def latest_sensor_packet(sock,pending):
    """Drain already queued complete samples, retaining any partial packet."""
    while len(pending)<53:
        chunk=sock.recv(53-len(pending))
        if not chunk: raise EOFError()
        pending.extend(chunk)
    for _ in range(4):
        if not select.select([sock],[],[],0)[0]: break
        try: chunk=sock.recv(65536)
        except BlockingIOError: break
        if not chunk: break
        pending.extend(chunk)
    count=len(pending)//53
    packet=bytes(pending[(count-1)*53:count*53])
    del pending[:count*53]
    return packet


def hello(sock):
    data = bytearray()
    decoder = json.JSONDecoder()
    while len(data) < MAX_HELLO:
        part = sock.recv(4096)
        if not part: raise EOFError()
        data.extend(part)
        try:
            text = data.decode()
            value, end = decoder.raw_decode(text.lstrip())
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if text.lstrip()[end:].strip() or not isinstance(value, dict) or not isinstance(value.get('ref'), str):
            raise ValueError('Saudação Cardboard inválida')
        return value
    raise ValueError('Saudação Cardboard excedeu o limite')


def sensor_angles(packet):
    if len(packet) != 53: raise ValueError('Sensor precisa de 53 bytes')
    x,y,z,w = struct.unpack_from('<4f', packet, 25)
    norm = math.sqrt(w*w+x*x+y*y+z*z)
    if not math.isfinite(norm) or norm < 1e-6: raise ValueError('Quaternion inválido')
    # Convention inferred from the experimental Cardboard transport.
    w,x,y,z = w/norm,-x/norm,-y/norm,z/norm
    roll = math.atan2(2*(w*x+y*z), 1-2*(x*x+y*y))
    pitch = math.asin(max(-1., min(1., 2*(w*y-z*x))))
    yaw = math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z))
    return yaw, pitch, roll


def mouse_sensor_angles(packet):
    """Legacy wire Euler fields, retained for non-Cardboard sensor modes."""
    if len(packet)!=53: raise ValueError('Sensor precisa de 53 bytes')
    x,y=struct.unpack_from('<2f',packet,13)
    if not all(math.isfinite(v) and abs(v)<=4*math.pi for v in (x,y)):
        raise ValueError('Euler inválido ou unidade não suportada')
    return x,y


def cardboard_mouse_pose(packet):
    """Extract yaw/pitch from the Cardboard head-view quaternion.

    Android's head-view matrix is column-major. The public client emits
    quaternion components with a common scale and a reversed Z component.
    Normalize before extracting Y-X-Z angles in the view coordinate system.
    """
    if len(packet)!=53: raise ValueError('Sensor precisa de 53 bytes')
    x,y,z,w=struct.unpack_from('<4f',packet,25)
    norm=math.hypot(x,y,z,w)
    if not math.isfinite(norm) or norm<1e-6: raise ValueError('Quaternion inválido')
    x,y,z,w=x/norm,y/norm,-z/norm,w/norm
    yaw=math.atan2(2*(x*z+w*y),1-2*(x*x+y*y))
    pitch=math.asin(max(-1.,min(1.,2*(w*x-y*z))))
    return yaw,pitch


class SensorFilter:
    """Exponential smoothing with wrap-around for angular coordinates."""
    def __init__(self):
        self.previous=None

    def reset(self):
        self.previous=None

    def update(self, angles, smoothing):
        alpha=max(0.,min(.9,float(smoothing)))
        if self.previous is None or alpha==0:
            self.previous=tuple(angles)
        else:
            self.previous=tuple((old+(1-alpha)*((new-old+math.pi)%(2*math.pi)-math.pi)+math.pi)%(2*math.pi)-math.pi
                                for old,new in zip(self.previous,angles))
        return self.previous


class LatestFrames:
    """Keep only the newest encoded frame so slow clients do not build a queue."""
    def __init__(self,stream):
        self.condition=threading.Condition()
        self.frame=None
        self.stamp=0.
        self.sequence=0
        self.ended=False
        self.thread=threading.Thread(target=self.read,args=(stream,),daemon=True)
        self.thread.start()

    def read(self,stream):
        try:
            for frame in units(stream,'mjpeg'):
                with self.condition:
                    self.frame=frame
                    self.stamp=time.monotonic()
                    self.sequence+=1
                    self.condition.notify_all()
        except (OSError,ValueError): pass
        finally:
            with self.condition:
                self.ended=True
                self.condition.notify_all()

    def next(self,after):
        with self.condition:
            self.condition.wait_for(lambda:self.sequence>after or self.ended,timeout=8)
            if self.sequence>after: return self.sequence,self.frame,self.stamp
            raise RuntimeError('Captura de vídeo encerrou ou não produziu quadros')


class CardboardServer:
    def __init__(self, options, discovery_port=7777, video_port=7777, sensor_port=5555, phone="", input_target=None):
        self.options = options
        self.input_target = input_target
        self.metrics = {}
        self.sample_stamp = 0.
        self.phone = phone
        self.video_port, self.sensor_port = video_port, sensor_port
        self.stop_event = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.bind(('0.0.0.0', discovery_port))
            self.sock.settimeout(.3)
        except BaseException:
            self.sock.close()
            raise
        self.state = 'Aguardando conexão Cardboard'
        self.error = ''
        self.sensor_state = 'Aguardando sensores'
        self.latest = None
        self.latest_euler = None
        self.latest_headview = None
        self.latest_quaternion = None
        self.sensor_stats = dict(packets=0,euler_valid=0,quaternion_valid=0,events=0,
                                 euler_changed=0.,quaternion_changed=0.,last_euler=None,last_quaternion=None)
        self.sequence = self.delivered = 0
        self.smoothing = 0.
        self.filter = SensorFilter()
        self.lock = threading.Lock()
        self.connections = []
        self.processes = []
        self.cursor_held=False
        self.keys=None
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def pause_mouse(self,held):
        self.cursor_held=held
        if self.input_target: self.input_target[0].motion.reset()

    def mouse_button(self,code,down):
        if not self.input_target: return False
        receiver,device=self.input_target
        if down and not receiver.enabled: return False
        try:
            if hasattr(device,'button'): device.button(code,down)
            else: return False
        except OSError as exc:
            self.error='Falha no botão do mouse · '+str(exc)
            return False
        return True

    def connect(self, ip, port):
        sock = socket.create_connection((ip,port), timeout=5)
        sock.settimeout(8)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        if port==self.video_port:
            # Bound kernel queuing; the client still controls frame requests.
            with contextlib.suppress(OSError):
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,128*1024)
            if hasattr(socket,'TCP_NOTSENT_LOWAT'):
                with contextlib.suppress(OSError):
                    sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NOTSENT_LOWAT,16*1024)
        with self.lock: self.connections.append(sock)
        return sock

    def sensor_loop(self, ip, done):
        while not self.stop_event.is_set() and not done.is_set():
            sock=None
            try:
                sock=self.connect(ip,self.sensor_port)
                self.sensor_state='Sensores conectados'
                if self.input_target: self.input_target[0].motion.reset()
                pending=bytearray()
                while not self.stop_event.is_set() and not done.is_set():
                    packet=latest_sensor_packet(sock,pending)
                    stamp=time.monotonic()
                    if hasattr(socket,'TCP_QUICKACK'):
                        with contextlib.suppress(OSError):
                            sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_QUICKACK,1)
                    # Euler and quaternion fields can be independently usable.
                    # An invalid quaternion must not suppress valid mouse axes.
                    try: angles=sensor_angles(packet)
                    except ValueError: angles=None
                    try: euler=mouse_sensor_angles(packet)
                    except ValueError: euler=None
                    try: headview=cardboard_mouse_pose(packet)
                    except ValueError: headview=None
                    with self.lock:
                        stats=self.sensor_stats
                        stats['packets']+=1
                        for name,values in (('euler',euler),('quaternion',angles)):
                            if values is None: continue
                            stats[name+'_valid']+=1
                            previous=stats['last_'+name]
                            if previous is not None and any(abs((a-b+math.pi)%(2*math.pi)-math.pi)>.001
                                                            for a,b in zip(values,previous)):
                                stats[name+'_changed']=stamp
                                stats['last_'+name]=values
                            elif previous is None:
                                stats['last_'+name]=values
                        self.latest=angles
                        self.latest_euler=euler
                        self.latest_headview=headview
                        self.latest_quaternion=struct.unpack_from('<4f',packet,25) if headview is not None else None
                        self.sample_stamp=stamp
                        self.sequence+=1
                    if self.input_target:
                        try: self.poll(*self.input_target)
                        except OSError as exc:
                            self.error='Falha na entrada local · '+str(exc)
                            self.input_target[0].enabled=False
                            if hasattr(self.input_target[1],'disable'): self.input_target[1].disable()
            except (OSError,EOFError):
                self.sensor_state='Sensores indisponíveis · reconectando'
            finally:
                if sock:
                    with contextlib.suppress(OSError): sock.close()
                    with self.lock:
                        if sock in self.connections: self.connections.remove(sock)
            done.wait(1)

    def session(self, ip):
        opts = self.options
        done = threading.Event()
        procs = []
        log = None
        sensor = None
        try:
            with self.connect(ip,self.video_port) as sock:
                if self.stop_event.is_set(): return
                greeting = hello(sock)
                support = greeting.get('videoSupport')
                if isinstance(support,str) and 'mjpeg' not in [x.strip().lower() for x in support.split(',')]:
                    raise ValueError('Cliente não anunciou MJPEG')
                reply = negotiation(greeting['ref'],self.sensor_port, self.options.get('lens',True), self.options.get('fake_roll',False))
                sock.sendall(reply)
                sock.settimeout(120)
                sensor = threading.Thread(target=self.sensor_loop,args=(ip,done),daemon=True)
                sensor.start()
                self.state = 'Conectado · aguardando captura'
                portal,encoder=commands(opts)
                log=open_log()
                env = os.environ.copy()
                for key in ('LD_LIBRARY_PATH','PYTHONHOME','TCL_LIBRARY','TK_LIBRARY'):
                    env.pop(key,None)
                if portal:
                    producer=subprocess.Popen(portal,stdout=subprocess.PIPE,stderr=log,env=env,**subprocess_options())
                    procs.append(producer)
                    output=subprocess.Popen(encoder,stdin=producer.stdout,stdout=subprocess.PIPE,
                                            stderr=log,env=env,**subprocess_options())
                    producer.stdout.close()
                else:
                    output=subprocess.Popen(encoder,stdout=subprocess.PIPE,stderr=log,env=env,**subprocess_options())
                procs.append(output)
                with self.lock: self.processes.extend(procs)
                frames = LatestFrames(output.stdout)
                frame_sequence=0
                sent_frame=False
                for request in iter(lambda:sock.recv(1024),b''):
                    if self.stop_event.is_set(): break
                    for _ in range(request.count(b'e')):
                        frame_sequence,frame,stamp=frames.next(frame_sequence)
                        start=time.monotonic()
                        # One write avoids a separate small header packet.
                        sock.settimeout(1.)
                        try: sock.sendall(struct.pack('>I',len(frame))+frame)
                        finally: sock.settimeout(120)
                        end=time.monotonic()
                        self.metrics.update(frame_queue_ms=(start-stamp)*1000,
                                            send_ms=(end-start)*1000,frame_bytes=len(frame))
                        self.state = 'Cardboard conectado'
                        sent_frame=True
                if not sent_frame and not self.stop_event.is_set():
                    raise RuntimeError('Cliente encerrou antes do primeiro quadro; verifique a versão do Trinus')
        finally:
            done.set()
            for proc in reversed(procs):
                if proc.poll() is None: proc.terminate()
                try: proc.wait(timeout=2)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
                if proc.stdout: proc.stdout.close()
            if log: log.close()
            with self.lock:
                self.processes.clear()
                for conn in self.connections:
                    with contextlib.suppress(OSError): conn.close()
                self.connections.clear()
                self.latest = None
                self.latest_euler = None
                self.latest_headview = None
                self.latest_quaternion = None
                self.sensor_state='Aguardando sensores'
                self.filter.reset()
            if sensor: sensor.join(timeout=1)
            if self.input_target and self.input_target[0].hmd: self.input_target[0].hmd.reset()

    def run(self):
        while not self.stop_event.is_set():
            try:
                if self.phone:
                    addr = (self.phone, 0)
                else:
                    data,addr = self.sock.recvfrom(256)
                    if data != b'e': continue
                ip=ipaddress.ip_address(addr[0])
                if not (ip.is_private or ip.is_loopback): continue
                self.error = ''
                self.state='Negociando conexão Cardboard'
                self.session(addr[0])
                if self.phone: self.stop_event.wait(3)
            except socket.timeout:
                self.state='Aguardando conexão Cardboard'
                continue
            except (OSError,ValueError,EOFError,RuntimeError,subprocess.SubprocessError) as exc:
                if not self.stop_event.is_set():
                    self.error = str(exc) or 'Conexão Cardboard encerrada'
                if self.phone: self.stop_event.wait(3)
            if not self.stop_event.is_set(): self.state='Aguardando conexão Cardboard'

    def poll(self, receiver, device):
        with self.lock:
            if self.delivered == self.sequence: return False
            self.delivered = self.sequence
            raw_angles=self.latest
            pose=self.filter.update(raw_angles,self.smoothing) if raw_angles is not None else None
            stamp=self.sample_stamp
            euler=self.latest_euler
            headview=getattr(self,'latest_headview',None)
            quaternion=getattr(self,'latest_quaternion',None)
        if receiver.hmd and quaternion is not None: receiver.hmd.headview(quaternion)
        if receiver.enabled and not self.cursor_held:
            motion=receiver.motion
            axes=(headview if motion.source=='headview' else euler if motion.source=='euler'
                  else (raw_angles[:2] if raw_angles is not None else None))
            if axes is not None:
                x,y=motion.update(*axes,receiver.multiplier)
                if (x or y) and device.move(x,y) is not False:
                    with self.lock: self.sensor_stats['events']+=1
        self.metrics["sensor_local_ms"]=(time.monotonic()-stamp)*1000
        return True

    def mouse_diagnostics(self):
        with self.lock:
            s=self.sensor_stats
            return {k:s[k] for k in ('packets','euler_valid','quaternion_valid','events',
                                      'euler_changed','quaternion_changed')}

    def close(self):
        self.stop_event.set()
        if self.keys: self.keys.close()
        self.sock.close()
        with self.lock:
            for conn in self.connections:
                with contextlib.suppress(OSError): conn.shutdown(socket.SHUT_RDWR)
            for proc in self.processes:
                with contextlib.suppress(ProcessLookupError): proc.terminate()
        self.thread.join(timeout=10)
