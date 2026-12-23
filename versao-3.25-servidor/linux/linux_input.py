"""Linux pointer input, relative motion and local addresses."""
import math
import os
import socket
import struct
import sys
import time
import threading

class Motion:
    def __init__(self, sensitivity=800, auto_adjust=False, clock=time.monotonic):
        self._lock = threading.RLock()
        self.sensitivity = sensitivity
        self.auto_adjust = auto_adjust
        self.invert_y = False
        self.invert_x = False
        self.smoothing = 0.
        self.source = "headview"
        self.clock = clock
        self.reset()

    def reset(self):
        with self._lock: self._reset()

    def _reset(self):
        # The next valid orientation becomes the neutral reference.
        self.previous = None
        self.filtered = None
        self.neutral = None
        self.last_sample = self.last_motion = None
        self.gain = 1.
        self.rx = self.ry = 0.

    def update(self, yaw, pitch, multiplier=1.):
        with self._lock: return self._update(yaw,pitch,multiplier)

    def _update(self, yaw, pitch, multiplier=1.):
        now=self.clock()
        if self.previous is None or (self.auto_adjust and self.last_sample is not None
                                      and now-self.last_sample>.5):
            self._reset()
            self.previous=self.filtered=self.neutral=(yaw,pitch)
            self.last_sample=self.last_motion=now
            return 0,0
        self._prior_sample=self.last_sample
        self.last_sample=now
        dt=max(0.,now-self._prior_sample)
        old_yaw,old_pitch=self.previous
        wrap=lambda a:(a+math.pi)%(2*math.pi)-math.pi
        dx,dy=wrap(yaw-old_yaw),wrap(pitch-old_pitch)
        self.previous=yaw,pitch
        # Discard orientation resets, while allowing rapid ordinary turns.
        if (abs(dx)>2.6 or abs(dy)>2.6) and dt<.1:
            self.filtered=(yaw,pitch)
            self.rx=self.ry=0.
            return 0,0
        if self.filtered is None: self.filtered=(old_yaw,old_pitch)
        fx,fy=self.filtered
        alpha=max(0.,min(.9,float(self.smoothing)))
        # Slider is the retained fraction at 60 Hz; time scaling keeps the
        # response consistent across sensor rates.
        keep=alpha**(dt*60) if alpha and dt>0 else (1. if alpha else 0.)
        dx,dy=wrap(yaw-fx)*(1-keep),wrap(pitch-fy)*(1-keep)
        self.filtered=(wrap(fx+dx),wrap(fy+dy))
        x=(-dx if self.invert_x else dx)*self.sensitivity*multiplier+self.rx
        y=(-dy if self.invert_y else dy)*self.sensitivity*multiplier+self.ry
        def quantize(v):
            nearest=round(v)
            return nearest if abs(v-nearest)<1e-8 else int(v)
        ix,iy=quantize(x),quantize(y)
        self.rx,self.ry=x-ix,y-iy
        return ix,iy

class UInput:
    def __init__(self):
        import fcntl
        self.fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
        try:
            # Linux uinput ioctls and input event codes.
            for event in (0, 1, 2):
                fcntl.ioctl(self.fd, 0x40045564, event)  # UI_SET_EVBIT
            for axis in (0, 1):
                fcntl.ioctl(self.fd, 0x40045566, axis)  # UI_SET_RELBIT
            for code in (0x110,0x111,0x112):
                fcntl.ioctl(self.fd, 0x40045565, code)  # UI_SET_KEYBIT
            name = b'VR Bridge relative pointer'
            descriptor = struct.pack('80sHHHHI', name, 3, 0x1209, 1, 1, 0) + bytes(1024)
            os.write(self.fd, descriptor)
            fcntl.ioctl(self.fd, 0x5501)  # UI_DEV_CREATE
        except BaseException:
            os.close(self.fd)
            raise

    def move(self, x, y):
        if not (x or y):
            return
        def event(typ, code, value):
            return struct.pack('@llHHi', 0, 0, typ, code, value)
        data = (event(2, 0, x) if x else b'') + (event(2, 1, y) if y else b'') + event(0, 0, 0)
        os.write(self.fd, data)

    def button(self,code,down):
        if code not in (0x110,0x111,0x112): raise ValueError('Botão inválido')
        def event(typ,code,value): return struct.pack('@llHHi',0,0,typ,code,value)
        os.write(self.fd,event(1,code,int(bool(down)))+event(0,0,0))

    def close(self):
        import fcntl
        try:
            fcntl.ioctl(self.fd, 0x5502)  # UI_DEV_DESTROY
        finally:
            os.close(self.fd)

def local_addresses():
    if sys.platform == 'win32':
        try: return ', '.join(sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET)}))
        except OSError: return 'Sem IPv4 ativo'
    import fcntl
    addresses = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            if name == 'lo':
                continue
            try:
                info = fcntl.ioctl(sock.fileno(), 0x8915, struct.pack('256s', name.encode()[:15]))
                addresses.append(socket.inet_ntoa(info[20:24]))
            except OSError:
                pass
    return ', '.join(addresses) or 'Sem IPv4 ativo'
