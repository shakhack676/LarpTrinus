"""Short, cancellable UI transitions driven by the Tk event loop."""
import time

def ease(t):
    t=max(0.,min(1.,t))
    return t*t*(3.-2.*t)

def blend(a,b,t):
    t=ease(t)
    rgb=lambda s: tuple(int(s[i:i+2],16) for i in (1,3,5))
    return '#'+''.join(f'{round(x+(y-x)*t):02x}' for x,y in zip(rgb(a),rgb(b)))

class Animator:
    def __init__(self,scheduler,clock=time.monotonic):
        self.scheduler=scheduler
        self.clock=clock
        self.job=None
        self.generation=0
    def cancel(self):
        self.generation+=1
        if self.job is not None:
            self.scheduler.after_cancel(self.job)
            self.job=None
    def start(self,duration,update,done=lambda:None):
        self.cancel()
        generation=self.generation
        start=self.clock()
        if duration<=0:
            update(1.);done();return
        update(0.)
        def step():
            if generation!=self.generation: return
            self.job=None
            t=min(1.,max(0.,(self.clock()-start)*1000/duration))
            update(t)
            if t>=1: done()
            else: self.job=self.scheduler.after(16,step)
        self.job=self.scheduler.after(16,step)

class SpringMotion:
    """Analytic damped spring in page units, independent of frame rate."""
    def __init__(self,position=0.,stiffness=300.,damping=1.1):
        import math
        if stiffness<=0 or damping<=1: raise ValueError('Use uma mola sobreamortecida')
        omega=math.sqrt(stiffness)
        spread=omega*math.sqrt(damping*damping-1)
        self.r1=-damping*omega+spread
        self.r2=-damping*omega-spread
        self.snap(position)
    def snap(self,position):
        self.position=self.target=float(position)
        self.velocity=0.
    def retarget(self,target):
        self.target=float(target)
    def advance(self,seconds):
        import math
        dt=max(0.,seconds)
        y=self.position-self.target
        a=(self.velocity-self.r2*y)/(self.r1-self.r2)
        b=y-a
        u=a*math.exp(self.r1*dt)
        v=b*math.exp(self.r2*dt)
        self.position=self.target+u+v
        self.velocity=self.r1*u+self.r2*v
        return self.position
    def clamp(self,low,high):
        if self.position<low:
            self.position=low
            if self.velocity<0: self.velocity=0.
        elif self.position>high:
            self.position=high
            if self.velocity>0: self.velocity=0.
    def settled(self,pixels_per_page):
        scale=max(1.,pixels_per_page)
        return abs(self.position-self.target)*scale<=.6 and abs(self.velocity)*scale<=8.

class SpringAnimator:
    """Retarget in place, preserving velocity and using elapsed time per frame."""
    def __init__(self,scheduler,clock=time.monotonic):
        self.scheduler=scheduler
        self.clock=clock
        self.motion=SpringMotion()
        self.job=None
        self.last=None
        self.generation=0
        self.limit=None
    def cancel(self):
        self.generation+=1
        if self.job is not None:
            self.scheduler.after_cancel(self.job)
            self.job=None
        self.last=None
    def advance(self,dt):
        self.motion.advance(dt)
        if self.limit is not None: self.motion.clamp(0.,self.limit)
    def snap(self,index):
        self.cancel()
        self.motion.snap(index)
    def move(self,index,scale,update,done,limit=None):
        now=self.clock()
        if self.last is not None:
            self.advance(now-self.last)
        self.cancel()
        self.limit=limit
        self.motion.retarget(index)
        self.last=now
        generation=self.generation
        update(self.motion.position)
        def step():
            if generation!=self.generation: return
            self.job=None
            now=self.clock()
            self.advance(now-self.last)
            self.last=now
            if self.motion.settled(scale()):
                self.snap(index)
                update(self.motion.position)
                done()
            else:
                update(self.motion.position)
                self.job=self.scheduler.after(12,step)
        self.job=self.scheduler.after(12,step)

def visible_pages(position,count,width,gap=45):
    """Pixel offsets of full-width pages intersecting the viewport."""
    width=max(1,width)
    stride=width+gap
    result={}
    origin=round(-position*stride)
    for index in range(max(0,int(position)-1),min(count,int(position)+3)):
        x=origin+index*stride
        if x<width and x+width>0: result[index]=x
    return result
