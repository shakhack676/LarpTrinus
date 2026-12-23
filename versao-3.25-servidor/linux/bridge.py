#!/usr/bin/env python3
"""Authenticated UDP orientation to Linux relative input."""
import argparse
import hmac
import math
import os
import secrets
import select
import socket
import struct
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Network byte order: magic, session, sequence, kind, yaw, pitch.
PACKET = struct.Struct('!4s16sQBfff')
MAGIC = b'VRB1'
TAG = 32


def encode(key, session, seq, kind, yaw=0., pitch=0., roll=0.):
    data = PACKET.pack(MAGIC, session, seq, kind, yaw, pitch, roll)
    return data + hmac.digest(key, data, 'sha256')


def decode(key, raw):
    if len(raw) != PACKET.size + TAG:
        return None
    data, tag = raw[:-TAG], raw[-TAG:]
    if not hmac.compare_digest(hmac.digest(key, data, 'sha256'), tag):
        return None
    magic, session, seq, kind, yaw, pitch, roll = PACKET.unpack(data)
    if magic != MAGIC or kind not in (0, 1, 2, 3, *range(10, 20)) or not all(map(math.isfinite, (yaw, pitch, roll))):
        return None
    if 10 <= kind <= 17:
        return (session, seq, kind, yaw, pitch, roll) if abs(yaw) <= 1 and abs(pitch) <= 1 and .3 <= roll <= 1.8 else None
    if kind in (18, 19):
        return (session, seq, kind, yaw, pitch, roll) if yaw == pitch == roll == 0 else None
    if kind == 2:
        return (session, seq, kind, yaw, pitch, roll) if .25 <= yaw <= 3 and pitch == 0 else None
    if abs(yaw) > math.pi + .001 or abs(pitch) > math.pi / 2 + .001 or abs(roll) > math.pi + .001:
        return None
    return session, seq, kind, yaw, pitch, roll


class Motion:
    def __init__(self, sensitivity=800, auto_adjust=False, clock=time.monotonic):
        self.sensitivity = sensitivity
        self.auto_adjust = auto_adjust
        self.clock = clock
        self.reset()

    def reset(self):
        # The next valid orientation becomes the neutral reference.
        self.previous = None
        self.neutral = None
        self.last_sample = self.last_motion = None
        self.gain = 1.
        self.rx = self.ry = 0.

    def update(self, yaw, pitch, multiplier=1.):
        now = self.clock()
        if self.previous is None or (self.auto_adjust and self.last_sample is not None
                                     and now - self.last_sample > .5):
            self.reset()
            self.previous = self.neutral = yaw, pitch
            self.last_sample = self.last_motion = now
            return 0, 0
        self.last_sample = now
        old_yaw, old_pitch = self.previous
        dx = (yaw - old_yaw + math.pi) % (2 * math.pi) - math.pi
        dy = pitch - old_pitch
        if abs(dx) > .8 or abs(dy) > .8:
            self.previous = yaw, pitch
            self.last_motion = now
            self.rx = self.ry = 0.
            return 0, 0
        gain = 1.
        if self.auto_adjust:
            # Keep small changes until they cross the threshold, so slow
            # deliberate turns still work. Quiet orientation becomes neutral.
            if math.hypot(dx, dy) < .0015:
                if now - self.last_motion > .5:
                    self.neutral = yaw, pitch
                    self.previous = yaw, pitch
                    self.last_motion = now
                    self.gain = 1.
                return 0, 0
            dt = max(.01, min(.25, now - self.last_motion))
            speed = math.hypot(dx, dy) / dt
            target = .7 + .55 * min(1., speed / 2.)
            self.gain += .25 * (target - self.gain)
            gain = self.gain
        self.previous = yaw, pitch
        self.last_motion = now
        x = dx * self.sensitivity * multiplier * gain + self.rx
        y = dy * self.sensitivity * multiplier * gain + self.ry
        ix, iy = int(x), int(y)
        self.rx, self.ry = x - ix, y - iy
        return ix, iy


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
            fcntl.ioctl(self.fd, 0x40045565, 0x110)  # UI_SET_KEYBIT BTN_LEFT for pointer classification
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

    def close(self):
        import fcntl
        try:
            fcntl.ioctl(self.fd, 0x5502)  # UI_DEV_DESTROY
        finally:
            os.close(self.fd)


class Receiver:
    def __init__(self, key, port):
        self.key = key
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('0.0.0.0', port))
        self.sock.setblocking(False)
        self.session = None
        self.seq = -1
        self.seen = 0.
        self.retired = set()
        self.motion = Motion()
        self.enabled = True
        self.multiplier = 1.
        self.hmd = None
        self.hands = None

    def poll(self, device):
        for _ in range(128):
            try:
                raw, addr = self.sock.recvfrom(2048)
            except BlockingIOError:
                break
            packet = decode(self.key, raw)
            if not packet:
                continue
            session, seq, kind, yaw, pitch, roll = packet
            if kind == 3:
                self.sock.sendto(raw, addr)
                continue
            now = time.monotonic()
            if session != self.session:
                if session in self.retired or (self.session is not None and now - self.seen < 2):
                    continue
                if self.session is not None:
                    self.retired.add(self.session)
                self.session, self.seq = session, -1
                self.motion.reset()
            if seq <= self.seq:
                continue
            if now - self.seen > .5:
                self.motion.reset()
            self.seq, self.seen = seq, now
            if 10 <= kind <= 19:
                if self.hands:
                    self.hands.packet(kind, yaw, pitch, roll)
                continue
            if kind == 2:
                self.multiplier = yaw
                continue
            if self.hmd and kind == 0: self.hmd.reset()
            if self.hmd and kind == 1: self.hmd.sensor(yaw,pitch,roll)
            if kind == 0 or not self.enabled:
                self.motion.reset()
            else:
                x, y = self.motion.update(yaw, pitch, self.multiplier)
                device.move(x, y)

    def close(self):
        self.sock.close()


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=None, help='Override da porta de orientação')
    parser.add_argument('--key', help='64 hexadecimal characters; default generates a new key')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--sensitivity', type=float, default=800)
    parser.add_argument('--dry-run', action='store_true', help='Simula movimento sem usar uinput')
    parser.add_argument('--enable-tracking', action='store_true', help='Ativa explicitamente o mouse no modo headless')
    args = parser.parse_args()
    if args.enable_tracking and not args.headless: parser.error('Use a interface para ativar o rastreamento')
    from network_config import load as load_ports, validate as validate_ports
    ports=load_ports()
    if args.port is not None: ports['orientation']=args.port
    try: ports=validate_ports(ports)
    except ValueError as exc: parser.error(str(exc))
    args.port=ports['orientation']
    args.ports=ports
    try:
        key = bytes.fromhex(args.key) if args.key else secrets.token_bytes(32)
        if len(key) != 32 or not 1 <= args.sensitivity <= 5000:
            raise ValueError('key must be 32 bytes and sensitivity 1–5000')
    except ValueError as exc:
        parser.error(str(exc))
    if args.dry_run:
        print('AVISO: --dry-run é simulado e não move o mouse real.', file=sys.stderr, flush=True)
    class Dry:
        def move(self, x, y):
            print('motion', x, y)
        def close(self):
            pass
    try:
        if sys.platform.startswith('linux'):
            from input_gate import InputGate
            device=InputGate(Dry if args.dry_run else UInput)
        elif args.dry_run: device=Dry()
        elif sys.platform == 'win32':
            from platform_input import WindowsInput
            device = WindowsInput()
        else: raise OSError('Plataforma sem backend de entrada')
        try:
            receiver = Receiver(key, args.port)
            receiver.enabled=False
            if args.enable_tracking:
                if not hasattr(device,'enable'): raise OSError('Ativação headless indisponível')
                device.enable()
                receiver.enabled=True
        except BaseException:
            device.close()
            raise
    except OSError as exc:
        message = f'Falha ao abrir entrada virtual ou UDP: {exc}. Consulte o README.'
        if not args.headless:
            try:
                import tkinter as tk
                from tkinter import messagebox
                root = tk.Tk()
                root.withdraw()
                messagebox.showerror('Larp Trinus', message)
                root.destroy()
            except Exception:
                pass
        sys.exit(message)
    from pose import PoseReceiver
    try:
        pose = PoseReceiver(key, port=ports['pose'])
    except OSError as exc:
        pose = None
        print('ARCore indisponível:', exc, file=sys.stderr)
    hmd = None
    if sys.platform.startswith('linux') and pose and pose.path:
        from hmd_feed import HmdFeed
        hmd = HmdFeed(pose.path.parent)
        receiver.hmd = hmd
        from hand_feed import HandFeed
        receiver.hands = HandFeed(pose.path.parent)
    from discovery import DiscoveryServer
    from headsets import current as current_headset
    try: discovery=DiscoveryServer(key,ports,current_headset)
    except OSError as exc:
        discovery=None
        print('Descoberta indisponível:',exc,file=sys.stderr)
    ar_motion = Motion(args.sensitivity)
    receiver.motion.sensitivity = args.sensitivity
    print(f'UDP port {args.port}\nPairing key: {key.hex()}', flush=True)
    try:
        if args.headless:
            while True:
                select.select([receiver.sock], [], [], .1)
                receiver.poll(device)
                if discovery: discovery.poll()
                if pose:
                    ar_motion.sensitivity = receiver.motion.sensitivity
                    pose.poll(ar_motion, device, receiver.enabled, hmd)
        else:
            from ui import run_ui
            run_ui(receiver,pose,hmd,ar_motion,device,key,args,local_addresses,discovery)
    except KeyboardInterrupt:
        pass
    finally:
        receiver.close()
        if pose: pose.close()
        if discovery: discovery.close()
        device.close()


if __name__ == '__main__':
    from cardboard_app import main as cardboard_main
    cardboard_main()
