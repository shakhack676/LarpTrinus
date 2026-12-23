import math
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'linux'))
from cardboard_pipeline import commands,filter_spec
from cardboard import CardboardServer,LatestFrames,latest_sensor_packet
from linux_input import Motion
from cardboard_capture import units


class LatencyTests(unittest.TestCase):
    def test_60fps_profile(self):
        import profiles
        self.assertEqual(profiles.validate({'fps':60})['fps'],60)
        with self.assertRaises(ValueError): profiles.validate({'fps':61})

    def test_single_encode_and_raw_portal(self):
        opts=dict(source='test',width=960,fps=30,quality=8,layout='sbs')
        portal,cmd=commands(opts)
        self.assertIsNone(portal)
        self.assertEqual(cmd.count('mjpeg'),1)
        self.assertNotIn('image2pipe',cmd[:cmd.index('-filter_complex')])
        self.assertIn('-flush_packets',cmd)
        portal,cmd=commands(dict(opts,source='wayland'))
        self.assertEqual(portal[-1],'raw')
        self.assertIn('rawvideo',cmd)
        self.assertIn('rgb24',cmd)

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_real_single_pass_layouts(self):
        for layout in ('flat','sbs','fake'):
            _,cmd=commands(dict(source='test',width=640,fps=60,quality=8,layout=layout))
            cmd[-1:-1]=['-frames:v','1']
            out=subprocess.run(cmd,capture_output=True,timeout=10)
            self.assertEqual(out.returncode,0,out.stderr.decode())
            self.assertTrue(out.stdout.startswith(b'\xff\xd8'))
            self.assertTrue(out.stdout.endswith(b'\xff\xd9'))

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg ausente')
    def test_single_pass_mask(self):
        with tempfile.TemporaryDirectory() as d:
            mask=str(Path(d)/'mask.png')
            subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=white:size=64x64',
                            '-frames:v','1','-threads','1',mask],check=True)
            _,cmd=commands(dict(source='test',width=640,fps=30,quality=8,layout='sbs',
                mask=dict(enabled=True,path=mask,rect=[0,0,20,20],dest=[40,40])))
            cmd[-1:-1]=['-frames:v','1']
            out=subprocess.run(cmd,capture_output=True,timeout=10)
            self.assertEqual(out.returncode,0,out.stderr.decode())
            self.assertTrue(out.stdout.startswith(b'\xff\xd8'))

    def test_latest_frames_discards_old(self):
        r,w=os.pipe()
        with os.fdopen(r,'rb',buffering=0) as reader:
            frames=LatestFrames(reader)
            os.write(w,b'\xff\xd8old\xff\xd9\xff\xd8new\xff\xd9')
            os.close(w)
            frames.thread.join(2)
            seq,frame,stamp=frames.next(0)
            self.assertEqual(seq,2)
            self.assertEqual(frame,b'\xff\xd8new\xff\xd9')
            self.assertGreater(stamp,0)

    def test_sensor_backlog_keeps_latest_and_partial(self):
        a,b=socket.socketpair()
        try:
            a.sendall(b'a'*53+b'b'*53+b'partial')
            pending=bytearray()
            self.assertEqual(latest_sensor_packet(b,pending),b'b'*53)
            self.assertEqual(pending,b'partial')
            a.sendall(b'c'*(53-len(pending)))
            self.assertEqual(latest_sensor_packet(b,pending),b'partial'+b'c'*46)
        finally: a.close();b.close()

    def test_sensor_worker_moves_without_ui_poll(self):
        listener=socket.socket()
        listener.bind(('127.0.0.1',0));listener.listen(1)
        got=threading.Event(); moves=[]
        class Device:
            def move(self,x,y):
                if x or y: moves.append((x,y));got.set()
        receiver=SimpleNamespace(motion=Motion(400,False),enabled=True,hmd=None,multiplier=1)
        server=CardboardServer({},discovery_port=0,sensor_port=listener.getsockname()[1],
                              input_target=(receiver,Device()))
        done=threading.Event()
        worker=threading.Thread(target=server.sensor_loop,args=('127.0.0.1',done),daemon=True)
        worker.start()
        conn=None
        try:
            listener.settimeout(3);conn,_=listener.accept()
            for yaw in (0.,.05):
                packet=bytearray(53)
                struct.pack_into('<4f',packet,25,0,math.sin(yaw/2),0,math.cos(yaw/2))
                struct.pack_into('<3f',packet,13,yaw,0.,0.)
                conn.sendall(packet)
                if yaw==0:
                    deadline=time.monotonic()+2
                    while receiver.motion.previous is None and time.monotonic()<deadline: time.sleep(.001)
            self.assertTrue(got.wait(3),'Sensor não chegou à entrada')
            self.assertTrue(moves)
            deadline=time.monotonic()+1
            while 'sensor_local_ms' not in server.metrics and time.monotonic()<deadline: time.sleep(.001)
            self.assertIn('sensor_local_ms',server.metrics)
        finally:
            done.set()
            if conn: conn.close()
            listener.close();server.close();worker.join(3)
