import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
import appearance
from motion import Animator, ease, blend

class Scheduler:
    def __init__(self): self.jobs={}; self.next=0; self.now=0.
    def after(self,delay,callback):
        self.next+=1;self.jobs[self.next]=callback;return self.next
    def after_cancel(self,job): self.jobs.pop(job,None)
    def advance(self,seconds):
        self.now+=seconds
        jobs=list(self.jobs.values());self.jobs.clear()
        for callback in jobs: callback()

class MotionTests(unittest.TestCase):
    def test_easing_and_colors(self):
        self.assertEqual(ease(-1),0)
        self.assertEqual(ease(2),1)
        self.assertEqual(ease(.5),.5)
        self.assertEqual(blend('#000000','#ffffff',0),'#000000')
        self.assertEqual(blend('#000000','#ffffff',1),'#ffffff')

    def test_cancel_and_replace(self):
        scheduler=Scheduler()
        animator=Animator(scheduler,clock=lambda:scheduler.now)
        values=[];done=[]
        animator.start(190,values.append,lambda:done.append('old'))
        stale=next(iter(scheduler.jobs.values()))
        animator.start(100,values.append,lambda:done.append('new'))
        stale()
        scheduler.advance(.05)
        self.assertEqual(done,[])
        scheduler.advance(.06)
        self.assertEqual(done,['new'])
        self.assertEqual(values[-1],1)
        self.assertFalse(scheduler.jobs)

    def test_reduced_motion_is_immediate(self):
        scheduler=Scheduler();values=[];done=[]
        Animator(scheduler).start(0,values.append,lambda:done.append(True))
        self.assertEqual(values,[1.])
        self.assertEqual(done,[True])
        self.assertFalse(scheduler.jobs)

    def test_preferences_preserve_each_other(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
            self.assertFalse(appearance.reduced_motion())
            appearance.save_motion(True)
            appearance.save(.98)
            self.assertTrue(appearance.reduced_motion())
            appearance.save_motion(False)
            self.assertEqual(appearance.load(),.98)

class SpringTests(unittest.TestCase):
    def test_simultaneous_translation_and_frame_independence(self):
        from motion import SpringMotion
        a=SpringMotion();a.retarget(1)
        b=SpringMotion();b.retarget(1)
        a.advance(.1)
        for _ in range(10): b.advance(.01)
        self.assertAlmostEqual(a.position,b.position)
        self.assertAlmostEqual(a.velocity,b.velocity)
        old=-a.position
        new=1-a.position
        self.assertLess(old,0)
        self.assertGreater(new,0)
        self.assertAlmostEqual(new-old,1)

    def test_retarget_preserves_velocity(self):
        from motion import SpringMotion
        m=SpringMotion();m.retarget(1);m.advance(.08)
        pos,vel=m.position,m.velocity
        m.retarget(0)
        self.assertEqual((m.position,m.velocity),(pos,vel))
        m.advance(.001)
        self.assertGreater(m.position,pos)
        m.advance(2)
        self.assertTrue(m.settled(1200))

    def test_bounds_and_settling(self):
        from motion import SpringMotion
        m=SpringMotion(0)
        m.position=-.1;m.velocity=-4
        m.clamp(0,9)
        self.assertEqual((m.position,m.velocity),(0,0))
        m.retarget(9);m.advance(2)
        self.assertTrue(m.settled(1200))

    def test_scheduler_retarget_and_cancel(self):
        from motion import SpringAnimator
        scheduler=Scheduler()
        animator=SpringAnimator(scheduler,clock=lambda:scheduler.now)
        values=[];done=[]
        animator.move(1,lambda:1200,values.append,lambda:done.append(1),limit=3)
        stale=next(iter(scheduler.jobs.values()))
        scheduler.advance(.08)
        velocity=animator.motion.velocity
        animator.move(0,lambda:1200,values.append,lambda:done.append(0),limit=3)
        self.assertAlmostEqual(animator.motion.velocity,velocity)
        stale()
        scheduler.advance(2)
        self.assertEqual(done,[0])
        self.assertEqual(values[-1],0)
        self.assertFalse(scheduler.jobs)

    def test_viewport_gap_and_boundaries(self):
        from motion import visible_pages
        self.assertEqual(visible_pages(0,4,1000),{0:0})
        self.assertEqual(visible_pages(2,4,1000),{2:0})
        mid=visible_pages(.5,4,1000)
        self.assertEqual(set(mid),{0,1})
        self.assertEqual(mid[1]-(mid[0]+1000),45)
