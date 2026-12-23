import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from linux_input import Motion
from input_gate import InputGate
import mouse_config
from mouse_shortcuts import MouseShortcuts,EVENT


class MouseConversionTests(unittest.TestCase):
    def test_linear_independent_of_speed(self):
        now=[0.]
        m=Motion(400,True,clock=lambda:now[0])
        self.assertEqual(m.update(0,0),(0,0))
        now[0]=.01
        self.assertEqual(m.update(.1,.05),(40,20))
        now[0]=.4
        x,y=m.update(.2,.1)
        self.assertLessEqual(abs(x-40),1);self.assertLessEqual(abs(y-20),1)

    def test_invert_wrap_and_recenter(self):
        now=[0.]
        m=Motion(400,True,clock=lambda:now[0]);m.invert_y=True
        m.update(3.13,0)
        now[0]=.01
        x,y=m.update(-3.13,.05)
        self.assertGreater(x,0);self.assertLess(y,0)
        now[0]=1
        self.assertEqual(m.update(0,0),(0,0))

    def test_settings_and_validation(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
            cfg=mouse_config.DEFAULT.copy();cfg['invert_y']=True
            mouse_config.save(cfg);self.assertTrue(mouse_config.load()['invert_y'])
            with self.assertRaises(ValueError): mouse_config.validate(dict(cfg,shortcuts=True,keyboard=''))
            with self.assertRaises(ValueError): mouse_config.validate(dict(cfg,button_key='5'))

    def test_shortcuts_and_release(self):
        r,w=os.pipe();events=[]
        cfg=dict(mouse_config.DEFAULT,shortcuts=True,keyboard='test')
        def button(code,down): events.append(('button',code,down));return True
        keys=MouseShortcuts(cfg,lambda held:events.append(('pause',held)),button,opener=lambda _:r)
        try:
            def send(code,value): os.write(w,EVENT.pack(0,0,1,code,value))
            send(6,1);send(6,0);send(7,1);send(7,2)
            deadline=time.monotonic()+2
            while len(events)<3 and time.monotonic()<deadline: time.sleep(.005)
            self.assertEqual(events[:3],[('pause',True),('pause',False),('button',0x111,True)])
            keys.release_button()
            self.assertEqual(events[-1],('button',0x111,False))
        finally: keys.close();os.close(w)

    def test_gate_releases_buttons(self):
        events=[]
        class Backend:
            def button(self,c,d): events.append((c,d))
            def close(self): events.append('close')
        g=InputGate(Backend);g.enable();g.button(0x111,True);g.disable()
        self.assertEqual(events,[(0x111,True),(0x111,False),'close'])
