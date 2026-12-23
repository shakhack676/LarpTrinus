"""ARCore pose input. Pose is exported locally; optional mouse projection."""
import hmac
import json
import math
import os
from pathlib import Path
import socket
import struct
import tempfile
import time

POSE = struct.Struct('!4s16sQQ7fB')


def decode(key, raw):
    if len(raw) != POSE.size + 32:
        return None
    data, tag = raw[:-32], raw[-32:]
    if not hmac.compare_digest(hmac.digest(key, data, 'sha256'), tag):
        return None
    magic, session, seq, stamp, *values, tracking = POSE.unpack(data)
    if magic != b'LRP1' or tracking not in (0, 1, 2) or not all(math.isfinite(v) for v in values):
        return None
    pos, quat = values[:3], values[3:]
    norm = sum(v*v for v in quat)
    if tracking and (abs(norm - 1) > .05 or any(abs(v) > 10000 for v in pos)):
        return None
    return session, seq, stamp, pos, quat, tracking


def angles(q):
    x, y, z, w = q
    fx = -2 * (x*z + w*y)
    fy = 2 * (w*x - y*z)
    fz = 2 * (x*x + y*y) - 1
    return math.atan2(fx, -fz), math.asin(max(-1, min(1, fy)))


class PoseReceiver:
    def __init__(self, key, port=4244):
        self.key = key
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('0.0.0.0', port))
        self.sock.setblocking(False)
        self.session = None
        self.seq = -1
        self.seen = 0
        self.retired = set()
        self.project_mouse = False
        self.path = None
        runtime = os.environ.get('XDG_RUNTIME_DIR')
        if runtime:
            folder = Path(runtime) / 'larp-trinus'
            folder.mkdir(mode=0o700, exist_ok=True)
            st = folder.lstat()
            if folder.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise PermissionError('Diretório de poses inseguro')
            self.path = folder / 'pose.json'
        self.error = ''

    def poll(self, motion, device, enabled, hmd=None):
        for _ in range(64):
            try: raw, _ = self.sock.recvfrom(1024)
            except BlockingIOError: break
            item = decode(self.key, raw)
            if not item: continue
            session, seq, stamp, pos, quat, tracking = item
            now = time.monotonic()
            if session != self.session:
                if session in self.retired or (self.session and now - self.seen < 2): continue
                if self.session: self.retired.add(self.session)
                self.session, self.seq = session, -1
                motion.reset()
            if seq <= self.seq: continue
            if now - self.seen > .5: motion.reset()
            self.seq, self.seen = seq, now
            if self.path:
                record = dict(timestamp_ns=stamp, received_monotonic_ns=time.monotonic_ns(),
                              position_m=pos, quaternion_xyzw=quat, tracking=bool(tracking),
                              coordinate_system='ARCore display-oriented camera, relative to recenter origin')
                try:
                    fd, tmp = tempfile.mkstemp(dir=self.path.parent)
                    try:
                        with os.fdopen(fd, 'w') as f: json.dump(record, f)
                        os.replace(tmp, self.path)
                    finally:
                        if os.path.exists(tmp): os.unlink(tmp)
                except OSError as exc: self.error = str(exc)
            if hmd: hmd.ar(pos,quat,tracking)
            if tracking == 2:
                motion.reset()
            if enabled and self.project_mouse and tracking:
                dx, dy = motion.update(*angles(quat))
                device.move(dx, dy)
            else:
                motion.reset()

    def close(self):
        self.sock.close()
