import ctypes
import json
import math
import os
from pathlib import Path
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from cardboard import CardboardServer, cardboard_mouse_pose, exact
from hmd_feed import HmdFeed
from input_gate import InputGate
from pointer_motion import Motion
from windows_capture import commands, desktop_rect
from windows_input import Input, WindowsInput


class CaptureTests(unittest.TestCase):
    def test_virtual_desktop_negative_coordinates(self):
        self.assertEqual(desktop_rect([(0,0,1920,1080),(-1280,0,1280,1024)]),(-1280,0,3200,1080))
        with self.assertRaises(ValueError): desktop_rect([])

    @patch('windows_capture.ffmpeg_path',return_value='ffmpeg.exe')
    def test_gdi_capture_is_single_image_without_cursor(self,_):
        portal,args=commands(dict(source='monitor',rect=(-1280,0,1280,720),width=960,fps=30,quality=8))
        self.assertIsNone(portal)
        self.assertEqual(args[args.index('-draw_mouse')+1],'0')
        self.assertEqual(args[args.index('-offset_x')+1],'-1280')
        self.assertIn('scale=960:-2,setsar=1',args)
        self.assertFalse(any('hstack' in a or 'split' in a for a in args))

    def test_invalid_options(self):
        with self.assertRaises(ValueError):
            commands(dict(source='desktop',rect=(0,0,0,100),width=960,fps=30,quality=8))
        with self.assertRaises(ValueError):
            commands(dict(source='test',width=960,fps=0,quality=8))


    @unittest.skipUnless(sys.platform=='win32','Requer Win32 real')
    def test_native_monitor_enumeration(self):
        from windows_capture import monitors
        if not monitors(): self.skipTest("Sessão Windows sem monitores interativos")

    @unittest.skipUnless(sys.platform=='win32','Requer Win32 real')
    def test_native_input_backend_initializes_without_events(self):
        dev=WindowsInput()
        dev.move(0,0)
        dev.close()


class InputTests(unittest.TestCase):
    def test_win32_layout_and_relative_events(self):
        self.assertEqual(ctypes.sizeof(Input),40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)
        events=[]
        def send(n,p,size):
            item=ctypes.cast(p,ctypes.POINTER(Input)).contents
            events.append((item.type,item.mi.dx,item.mi.dy,item.mi.dwFlags,size))
            return n
        dev=WindowsInput(send)
        dev.move(4,-7);dev.button(0x110,True);dev.button(0x110,False)
        self.assertEqual([e[1:4] for e in events],[(4,-7,1),(0,0,2),(0,0,4)])

    def test_blocked_sendinput_reported(self):
        with self.assertRaises(OSError): WindowsInput(lambda *a:0).move(1,0)

    def test_disabled_gate_does_not_emit(self):
        gate=InputGate(lambda:WindowsInput(lambda *a:1))
        self.assertFalse(gate.move(3,1))
        gate.enable();self.assertTrue(gate.move(3,1));gate.disable()
        self.assertFalse(gate.move(3,1))

    def test_motion_wrap_and_inversion(self):
        t=[0.];m=Motion(100,False,lambda:t[0]);m.invert_y=True
        m.update(math.pi-.02,0);t[0]+=.02
        self.assertEqual(m.update(-math.pi+.02,.1),(4,-10))

    def test_headview_and_export(self):
        p=bytearray(53);a=.3
        struct.pack_into('<4f',p,25,0,57.3*math.sin(a/2),0,57.3*math.cos(a/2))
        self.assertAlmostEqual(cardboard_mouse_pose(p)[0],a,places=5)
        with tempfile.TemporaryDirectory() as d:
            h=HmdFeed(d);h.enabled=True
            h.headview((0,0,0,1));h.headview((0,math.sin(a/2),0,math.cos(a/2)))
            fields=h.path.read_text().split()
            self.assertEqual(fields[1],'1')
            self.assertAlmostEqual(float(fields[7]),-math.sin(a/2),places=5)
            h.reset();self.assertEqual(h.path.read_text().split()[1],'0')


@unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg não instalado')
class LoopbackTests(unittest.TestCase):
    def test_cardboard_handshake_video_and_sensor(self):
        video=socket.socket();sensor=socket.socket()
        for s in (video,sensor):
            s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(6)
        moves=[];event=threading.Event()
        class Device:
            def move(self,x,y): moves.append((x,y));event.set();return True
        receiver=SimpleNamespace(motion=Motion(400,False),enabled=True,multiplier=1.,hmd=None)
        opts=dict(source='test',width=640,fps=15,quality=8,layout='flat')
        client=imu=None;server=None
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'LOCALAPPDATA':d}):
            try:
                server=CardboardServer(opts,discovery_port=0,video_port=video.getsockname()[1],
                    sensor_port=sensor.getsockname()[1],input_target=(receiver,Device()))
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
                    udp.sendto(b'e',('127.0.0.1',server.sock.getsockname()[1]))
                client,_=video.accept();client.settimeout(8)
                client.sendall(json.dumps({'ref':'test-reference','videoSupport':'mjpeg'}).encode())
                reply_bytes=b''
                while True:
                    chunk=client.recv(4096)
                    if not chunk: self.fail("Conexão encerrou antes da resposta")
                    reply_bytes+=chunk
                    try: reply=json.loads(reply_bytes);break
                    except json.JSONDecodeError: pass
                self.assertEqual(reply['project'],'Windows')
                self.assertEqual(reply['videostream'],'mjpeg')
                imu,_=sensor.accept();imu.settimeout(5)
                for angle in (0.,.1):
                    packet=bytearray(53)
                    struct.pack_into('<4f',packet,25,0,math.sin(angle/2),0,math.cos(angle/2))
                    imu.sendall(packet)
                    if angle==0:
                        deadline=time.monotonic()+3
                        while receiver.motion.previous is None and time.monotonic()<deadline: time.sleep(.001)
                self.assertTrue(event.wait(4))
                self.assertGreater(moves[0][0],0)
                client.sendall(b'e')
                size=struct.unpack('>I',exact(client,4))[0]
                frame=exact(client,size)
                self.assertTrue(frame.startswith(b'\xff\xd8') and frame.endswith(b'\xff\xd9'))
                self.assertGreaterEqual(server.mouse_diagnostics()['packets'],2)
            finally:
                if client: client.close()
                if imu: imu.close()
                if server: server.close()
                video.close();sensor.close()


if __name__=='__main__': unittest.main()
