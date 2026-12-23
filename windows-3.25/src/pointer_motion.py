"""Portable relative motion filtering from Larp Trinus 3.25."""
import math
import threading
import time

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

