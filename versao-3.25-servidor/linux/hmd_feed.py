"""Local pose feed for the optional OpenVR extended-display driver."""
import math
import os
from pathlib import Path
import tempfile
import time


def mul(a,b):
    w,x,y,z=a; v,i,j,k=b
    return (w*v-x*i-y*j-z*k, w*i+x*v+y*k-z*j,
            w*j-x*k+y*v+z*i, w*k+x*j-y*i+z*v)


def conjugate(q): return (q[0],-q[1],-q[2],-q[3])


def orientation(yaw,pitch,roll):
    a,b,c=-yaw/2,pitch/2,roll/2
    return mul(mul((math.cos(a),0,math.sin(a),0),
                   (math.cos(b),math.sin(b),0,0)),
               (math.cos(c),0,0,math.sin(c)))


class HmdFeed:
    def __init__(self, folder):
        self.path=Path(folder)/'hmd.txt'
        self.origin=None
        self.enabled=False

    def write(self, pos, quat, valid=True):
        if not self.enabled: return
        try:
            fd,tmp=tempfile.mkstemp(dir=self.path.parent)
        except OSError:
            self.enabled=False
            return
        try:
            with os.fdopen(fd,'w') as f:
                f.write(' '.join(map(str,(time.monotonic_ns(),int(valid),*pos,*quat))))
            os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    def reset(self):
        self.origin=None
        self.write((0,0,0),(1,0,0,0),False)

    def sensor(self,yaw,pitch,roll):
        if not self.enabled: return
        q=orientation(yaw,pitch,roll)
        if self.origin is None: self.origin=q
        self.write((0,0,0),mul(conjugate(self.origin),q))

    def ar(self,pos,xyzw,tracking):
        if not self.enabled: return
        if not tracking:
            self.reset()
            return
        x,y,z,w=xyzw
        self.write(pos,(w,x,y,z))
