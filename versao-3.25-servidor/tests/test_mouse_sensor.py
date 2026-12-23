"""Synthetic orientation, filtering and relative-pointer regression tests."""
import math
from pathlib import Path
import random
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from cardboard import mouse_sensor_angles
from linux_input import Motion

class MouseSensorTests(unittest.TestCase):
    def test_packet_euler_fields(self):
        p=bytearray(53)
        struct.pack_into('<3f',p,13,.4,-.2,.8)
        x,y=mouse_sensor_angles(p)
        self.assertAlmostEqual(x,.4,places=6);self.assertAlmostEqual(y,-.2,places=6)
        struct.pack_into('<f',p,13,float('nan'))
        with self.assertRaises(ValueError): mouse_sensor_angles(p)

    def test_headview_scaled_quaternion_axes(self):
        from cardboard import cardboard_mouse_pose
        for axis,expected in ((1,(math.pi/2,0)),(0,(0,math.pi/2))):
            packet=bytearray(53)
            q=[0.,0.,0.,math.cos(math.pi/4)*57.29578]
            q[axis]=math.sin(math.pi/4)*57.29578
            struct.pack_into('<4f',packet,25,*q)
            actual=cardboard_mouse_pose(packet)
            for a,b in zip(actual,expected): self.assertAlmostEqual(a,b,places=5)
        with self.assertRaises(ValueError): cardboard_mouse_pose(bytes(53))

    def test_directions_inversion_and_wrap(self):
        clock=[0.];m=Motion(100,False,lambda:clock[0])
        m.update(0,0);clock[0]+=.02
        self.assertEqual(m.update(.2,-.2),(20,-20))
        clock[0]+=.02
        self.assertEqual(m.update(0,0),(-20,20))
        m.invert_x=m.invert_y=True;clock[0]+=.02
        self.assertEqual(m.update(.2,.2),(-20,-20))
        m.reset();m.invert_x=m.invert_y=False
        m.update(math.pi-.02,0);clock[0]+=.02
        self.assertEqual(m.update(-math.pi+.02,0),(4,0))
        clock[0]+=.02
        self.assertEqual(m.update(math.pi-.02,0),(-4,0))

    def test_fast_turns_and_recenter(self):
        clock=[0.];m=Motion(400,True,lambda:clock[0]);m.smoothing=.25
        m.update(0,0);total=0
        for i in range(1,101):
            clock[0]+=.016
            yaw=(i*.12+math.pi)%(2*math.pi)-math.pi
            total+=m.update(yaw,0)[0]
        self.assertLess(abs(total-100*.12*400),100)
        clock[0]+=1
        self.assertEqual(m.update(1,1),(0,0))
        m.reset();self.assertEqual(m.update(-1,-1),(0,0))

    def test_smoothing_reduces_noise_without_losing_step(self):
        rng=random.Random(6);noise=[rng.gauss(0,.008) for _ in range(300)]
        def run(alpha):
            clock=[0.];m=Motion(1000,False,lambda:clock[0]);m.smoothing=alpha
            m.update(0,0);pos=0;positions=[]
            for n in noise:
                clock[0]+=1/60;pos+=m.update(n,0)[0];positions.append(pos)
            return sum(abs(b-a) for a,b in zip(positions,positions[1:]))
        self.assertLess(run(.25),run(0))
        clock=[0.];m=Motion(1000,False,lambda:clock[0]);m.smoothing=.25
        m.update(0,0);total=0
        for _ in range(30):
            clock[0]+=1/60;total+=m.update(.2,0)[0]
        self.assertLessEqual(abs(total-200),1)

    def test_smoothing_time_constant(self):
        def response(hz):
            clock=[0.];m=Motion(1000,False,lambda:clock[0]);m.smoothing=.25
            m.update(0,0);total=0
            for _ in range(round(hz*.05)):
                clock[0]+=1/hz;total+=m.update(.2,0)[0]
            return total
        self.assertLessEqual(abs(response(60)-response(120)),2)

    def test_server_routes_euler_to_mouse_without_changing_pose(self):
        from cardboard import CardboardServer,SensorFilter
        import threading,time
        from types import SimpleNamespace
        server=CardboardServer.__new__(CardboardServer)
        server.lock=threading.Lock();server.filter=SensorFilter()
        server.smoothing=0;server.delivered=0;server.sequence=1
        server.sensor_stats={'events':0}
        server.latest=(.8,.7,.6);server.latest_euler=(0.,0.)
        server.sample_stamp=time.monotonic();server.metrics={};server.cursor_held=False
        clock=[0.];motion=Motion(100,False,lambda:clock[0])
        motion.source="euler"
        poses=[];moves=[]
        receiver=SimpleNamespace(motion=motion,enabled=True,multiplier=1.,
                                 hmd=SimpleNamespace(sensor=lambda *a:poses.append(a)))
        device=SimpleNamespace(move=lambda *a:moves.append(a))
        server.poll(receiver,device)
        server.sequence+=1;server.latest_euler=(.2,-.1);clock[0]+=.02
        server.poll(receiver,device)
        self.assertEqual(moves[-1],(20,-10))
        self.assertEqual(poses[-1],(.8,.7,.6))
        motion.source='quaternion';motion.reset()
        server.sequence+=1;clock[0]+=.02
        server.poll(receiver,device)
        self.assertEqual(moves[-1],(20,-10))  # recenter emits no event

    def test_valid_euler_survives_invalid_quaternion(self):
        import socket,threading,time
        from types import SimpleNamespace
        from cardboard import CardboardServer
        listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1)
        listener.settimeout(3)
        moved=threading.Event();events=[]
        def move(x,y): events.append((x,y));moved.set();return True
        receiver=SimpleNamespace(motion=Motion(400,False),enabled=True,hmd=None,multiplier=1.)
        server=CardboardServer({},discovery_port=0,sensor_port=listener.getsockname()[1],
                               input_target=(receiver,SimpleNamespace(move=move)))
        done=threading.Event()
        t=threading.Thread(target=server.sensor_loop,args=('127.0.0.1',done),daemon=True);t.start()
        conn=None
        try:
            conn,_=listener.accept()
            # Quaternion remains zero and is invalid, while Euler is valid.
            receiver.motion.source='euler'
            for x in (0.,.15):
                packet=bytearray(53);struct.pack_into('<3f',packet,13,x,0.,0.)
                conn.sendall(packet)
                if x==0.:
                    deadline=time.monotonic()+2
                    while receiver.motion.previous is None and time.monotonic()<deadline:
                        time.sleep(.001)
            self.assertTrue(moved.wait(3))
            stats=server.mouse_diagnostics()
            self.assertEqual(stats['quaternion_valid'],0)
            self.assertGreaterEqual(stats['euler_valid'],2)
            self.assertGreaterEqual(stats['events'],1)
            self.assertTrue(events[0][0]>0)
        finally:
            done.set()
            if conn: conn.close()
            listener.close();server.close();t.join(3)
